from functools import lru_cache
from pathlib import Path
from fastapi import Depends, HTTPException, status
from pydantic import BaseModel, Field
import structlog
import yaml

from gateway_python.auth import UserContext, get_current_user
from gateway_python.config import get_settings

logger = structlog.get_logger("gateway_python.policy")


class ModelRule(BaseModel):
    allowed_principals: set[str] = Field(default_factory=set)

class RolePolicy(BaseModel):
    description: str = ""
    allowed_models: set[str] = Field(default_factory=set)
    allowed_scopes: set[str] = Field(default_factory=set)
    allowed_routes: set[str] = Field(default_factory=set)

class RouteRule(BaseModel):
    required_roles: set[str] = Field(default_factory=set)
    required_scopes: set[str] = Field(default_factory=set)


class PolicyBundle(BaseModel):
    role_policies: dict[str, RolePolicy] = Field(default_factory=dict)

    def resolve_for_roles(self, roles: list[str]) -> tuple[set[str], set[str], set[str]]:
        """Unions allowed models, scopes, and routes across all roles held by the caller."""
        models: set[str] = set()
        scopes: set[str] = set()
        routes: set[str] = set()

        for role_name in roles:
            rp = self.role_policies.get(role_name)
            if rp:
                models.update(rp.allowed_models)
                scopes.update(rp.allowed_scopes)
                routes.update(rp.allowed_routes)

        return models, scopes, routes


def _load_policies_from_dir(policy_dir: Path) -> PolicyBundle:
    if not policy_dir.exists() or not policy_dir.is_dir():
        raise RuntimeError(f"Policy directory not found: {policy_dir}")

    yaml_files = sorted(list(policy_dir.glob("*.yaml")) + list(policy_dir.glob("*.yml")))
    if not yaml_files:
        raise RuntimeError(f"No .yaml/.yml policy files found in: {policy_dir}")

    merged_role_policies: dict[str, dict] = {}
    for file_path in yaml_files:
        raw = yaml.safe_load(file_path.read_text(encoding="utf-8")) or {}
        for role_name, cfg in raw.get("role_policies", {}).items():
            existing = merged_role_policies.setdefault(
                role_name,
                {"description": "", "allowed_models": [], "allowed_scopes": [], "allowed_routes": []},
            )
            if cfg.get("description"):
                existing["description"] = cfg["description"]
            existing["allowed_models"].extend(cfg.get("allowed_models", []))
            existing["allowed_scopes"].extend(cfg.get("allowed_scopes", []))
            existing["allowed_routes"].extend(cfg.get("allowed_routes", []))

    bundle = PolicyBundle(role_policies=merged_role_policies)
    logger.info(
        "role_policies_loaded",
        directory=str(policy_dir),
        files=[f.name for f in yaml_files],
        roles=list(bundle.role_policies.keys()),
    )
    return bundle


@lru_cache
def get_policy_bundle() -> PolicyBundle:
    settings = get_settings()
    return _load_policies_from_dir(settings.policy_dir)


def reload_policies() -> PolicyBundle:
    """Clears the cache and re-reads all YAML files from disk without restarting."""
    get_policy_bundle.cache_clear()
    return get_policy_bundle()


def require_route_policy(route_key: str, required_scope: str | None = None):
    """Enforces that at least one of the caller's DB roles grants access to `route_key` (and optional scope)."""

    async def _checker(
        user: UserContext = Depends(get_current_user),
        bundle: PolicyBundle = Depends(get_policy_bundle),
    ) -> UserContext:
        _, role_scopes, role_routes = bundle.resolve_for_roles(user.roles)

        if "*" not in role_routes and route_key not in role_routes:
            logger.warning("policy_denied_route", user_id=user.user_id, roles=user.roles, route=route_key)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Roles {user.roles} are not permitted to access '{route_key}'",
            )

        if required_scope:
            # Caller's token scope AND role policy must both permit the scope
            token_ok = "*" in user.scopes or required_scope in user.scopes
            role_ok = "*" in role_scopes or required_scope in role_scopes
            if not (token_ok and role_ok):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Missing required scope '{required_scope}'",
                )

        return user

    return _checker




def enforce_model_policy(
    user: UserContext, model: str, bundle: PolicyBundle | None = None
) -> None:
    """Checks if any of the user's assigned DB roles allow `model` in YAML."""
    policies = bundle or get_policy_bundle()
    allowed_models, _, _ = policies.resolve_for_roles(user.roles)

    if "*" not in allowed_models and model not in allowed_models:
        logger.warning("policy_denied_model", user_id=user.user_id, roles=user.roles, model=model)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Roles {user.roles} are not authorized to use model '{model}'",
        )