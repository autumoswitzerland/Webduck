# ------------------------------------------------------------------------------
# Copyright (c) 2026 autumo GmbH. All rights reserved.
#
# Licensed under the GNU Affero General Public License v3.0 (AGPLv3).
# See LICENSE file in the project root for full license information.
#
# This file is part of WebDuck. WebDuck is free software: you can redistribute
# it and/or modify it under the terms of the GNU Affero General Public License
# as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
# ------------------------------------------------------------------------------

# =============================================================================
#  WebDuck — Authentication Manager
#  ---------------------------------------------------------------------------
#  JWT token generation/verification and bcrypt password hashing.
#
#  Provides AdminManager for admin user CRUD with JWT-based auth, and
#  ProjectAuth for project-scoped database access via project keys.
#
#  Project:   WebDuck
#  Author:    autumo GmbH
#  Date:      2026-07-20
# =============================================================================

"""WebDuck authentication module - JWT and bcrypt."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import bcrypt
import jwt


class AuthManager:
    """Authentication manager for admin users.

    Manages admin user credentials stored as bcrypt hashes in a JSON file,
    and issues/verifies JWT tokens for API session authentication.
    """

    def __init__(self, data_dir: Path, jwt_secret: str, jwt_algorithm: str = "HS256"):
        self.data_dir = data_dir
        self.users_file = data_dir / ".users.json"
        self.jwt_secret = jwt_secret
        self.jwt_algorithm = jwt_algorithm
        self._users: dict[str, dict] = {}
        self._load_users()

    def _load_users(self) -> None:
        """Load users from file."""
        if self.users_file.exists():
            with open(self.users_file) as f:
                self._users = json.load(f)

    def _save_users(self) -> None:
        """Save users to file."""
        with open(self.users_file, "w") as f:
            json.dump(self._users, f, indent=2)

    def create_user(self, username: str, password: str) -> bool:
        """Create a new admin user.

        Bcrypt automatically generates a random salt via gensalt() and
        embeds it in the resulting hash string (format: $2b$...).
        This means we never store the salt separately — it is self-contained
        in the hash, which is a standard bcrypt convention.
        """
        if username in self._users:
            return False

        # bcrypt.hashpw() accepts bytes; we encode the password to UTF-8.
        # gensalt() with default rounds (12) provides a good balance of
        # security and performance for interactive login.
        password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        self._users[username] = {
            "password_hash": password_hash,
            "created_at": datetime.now(UTC).isoformat(),
        }
        self._save_users()
        return True

    def verify_user(self, username: str, password: str) -> bool:
        """Verify user credentials.

        Uses constant-time comparison internally via bcrypt.checkpw(),
        which prevents timing-based side-channel attacks.
        """
        user = self._users.get(username)
        if not user:
            return False
        return bcrypt.checkpw(password.encode(), user["password_hash"].encode())

    def user_exists(self, username: str) -> bool:
        """Check if user exists."""
        return username in self._users

    def list_users(self) -> list[str]:
        """List all usernames."""
        return list(self._users.keys())

    def delete_user(self, username: str) -> bool:
        """Delete a user."""
        if username not in self._users:
            return False
        del self._users[username]
        self._save_users()
        return True

    def create_jwt_token(self, username: str, expire_minutes: int = 60) -> str:
        """Create a JWT token.

        Token payload claims:
          - "sub" (subject): The authenticated username. This is the standard
            claim for identifying the principal — verified callers are
            retrieved via payload["sub"] throughout the API.
          - "iat" (issued-at): Timestamp of token creation. Enables auditing
            and token age checks if needed in the future.
          - "exp" (expiration): Standard claim enforced by PyJWT — tokens
            past this timestamp are rejected automatically by jwt.decode().
            Default 60 minutes balances security vs. user convenience for
            an internal tool.

        Uses HS256 (HMAC-SHA256) which is a symmetric signing algorithm
        appropriate for single-server deployments where the same process
        both creates and verifies tokens. No public/private key overhead.
        """
        payload = {
            "sub": username,
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=expire_minutes),
        }
        return jwt.encode(payload, self.jwt_secret, algorithm=self.jwt_algorithm)

    def verify_jwt_token(self, token: str) -> str | None:
        """Verify JWT token and return username.

        Returns the "sub" claim (username) on success, or None if the token
        is expired, tampered, or malformed. The broad except clause is
        intentional — PyJWT raises specific InvalidTokenError subclasses
        for all failure modes (expired, invalid signature, malformed), and
        we treat all of them uniformly as auth failure.
        """
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload.get("sub")
        except jwt.InvalidTokenError:
            return None


class ProjectAuth:
    """Project-level authentication for database access.

    Provides optional per-database password protection within projects.
    Unlike AdminManager (which always requires credentials), ProjectAuth
    supports an "open access" model: if no password has been set for a
    database, all requests are granted access. This is useful for local/
    development deployments where frictionless access is preferred.

    Security model:
      - Passwords are bcrypt-hashed, same as admin users.
      - Separate read and write password hashes allow read-only sharing.
      - Write access implicitly grants read access (checked in
        has_database_access).
      - Config is stored per-project in <data_dir>/<project>/.project.json.
    """

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir

    def _get_project_config_path(self, project: str) -> Path:
        """Get path to project config file."""
        return self.data_dir / project / ".project.json"

    def get_project_config(self, project: str) -> dict:
        """Get project configuration."""
        config_path = self._get_project_config_path(project)
        if not config_path.exists():
            return {}
        with open(config_path) as f:
            return json.load(f)

    def set_database_password(
        self, project: str, database: str, password: str, access_level: str = "read"
    ) -> bool:
        """Set password for database access.

        Stores a bcrypt hash keyed by access_level (e.g. "read_password_hash"
        or "write_password_hash"). This allows independent passwords for
        read-only vs. read-write access to the same database.
        """
        config_path = self._get_project_config_path(project)
        config = self.get_project_config(project)

        if "databases" not in config:
            config["databases"] = {}
        if database not in config["databases"]:
            config["databases"][database] = {}

        # Same bcrypt approach as admin passwords — self-contained salt.
        password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        config["databases"][database][f"{access_level}_password_hash"] = password_hash

        # Ensure the project directory exists before writing config.
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)
        return True

    def verify_database_password(
        self, project: str, database: str, password: str, access_level: str = "read"
    ) -> bool:
        """Verify database password. No password set = open access.

        The open-access fallback (returning True when no password is set)
        means this function only rejects requests when a password EXISTS
        but doesn't match. This is intentional for local-first usage —
        users can protect databases when needed but aren't forced to.
        """
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        password_hash = db_config.get(f"{access_level}_password_hash")

        if not password_hash:
            # No hash stored for this access level — check if ANY password
            # is set. If none at all, grant open access. If only a different
            # level's password exists, deny (e.g. write-only configured but
            # no read password = no read access).
            if not self.has_database_password(project, database):
                return True
            return False

        return bcrypt.checkpw(password.encode(), password_hash.encode())

    def has_database_access(
        self, project: str, database: str, password: str, access_level: str = "read"
    ) -> bool:
        """Check if password grants access to database.

        Access escalation logic: write passwords implicitly grant read
        access. This avoids needing two passwords when a user should
        have full access — a single write-level credential covers both.
        """
        if self.verify_database_password(project, database, password, access_level):
            return True
        # Write access also grants read access
        if access_level == "read":
            return self.verify_database_password(project, database, password, "write")
        return False

    def has_database_password(self, project: str, database: str) -> bool:
        """Check if a password is set for a database.

        Checks both read and write password hashes. Used to distinguish
        between "no password configured" (open access) and "password
        configured but wrong" (denied).
        """
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        return bool(db_config.get("read_password_hash") or db_config.get("write_password_hash"))

    def is_database_write_protected(self, project: str, database: str) -> bool:
        """Check if a database is write-protected (read-only).

        Write protection is independent of passwords: passwords answer
        *who* may access a database, the write-protect flag answers *what*
        may be done to it. A protected database can only be opened
        read-only, so the data is safe from accidental or malicious
        modification even with valid credentials.
        """
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        return bool(db_config.get("write_protected"))

    def set_database_write_protected(self, project: str, database: str, protected: bool) -> bool:
        """Set or clear the write-protection (read-only) flag for a database.

        Stored in the project config as ``databases.<db>.write_protected``.
        ``True`` makes the database read-only: the storage engine opens it
        with a read-only DuckDB connection, so any write attempt (SQL DML/
        DDL, import, compaction) is rejected.
        """
        config_path = self._get_project_config_path(project)
        config = self.get_project_config(project)

        if "databases" not in config:
            config["databases"] = {}
        if database not in config["databases"]:
            config["databases"][database] = {}

        if protected:
            config["databases"][database]["write_protected"] = True
        else:
            config["databases"][database].pop("write_protected", None)
            # Drop an empty per-database entry so no leftover config remains.
            if not config["databases"][database]:
                del config["databases"][database]

        # Ensure the project directory exists before writing config.
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)
        return True

    def is_database_external_access_enabled(self, project: str, database: str) -> bool:
        """Check whether external file/URL access is enabled for a database.

        External access is independent of write protection and passwords.
        Missing setting means legacy behavior: external access enabled for
        databases that existed before this feature. Newly created or newly
        discovered databases get an explicit disabled setting.

        The ``_external_access_migrated`` marker is used to preserve legacy
        behavior for pre-existing databases while keeping newly appearing
        databases locked by default.
        """
        config = self.get_project_config(project)
        self._ensure_external_access_migrated(project, config)
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        if "external_access" in db_config:
            return bool(db_config["external_access"])
        # After migration, missing means newly discovered database -> locked.
        # Before migration (should be rare after ensure), be safe for legacy.
        if config.get("_external_access_migrated"):
            return False
        return True

    def set_database_external_access(self, project: str, database: str, enabled: bool) -> bool:
        """Set whether external file/URL access is allowed for a database.

        Stored as ``databases.<db>.external_access``.  ``False`` blocks
        DuckDB file operations such as COPY, read_*_auto and ATTACH.
        """
        config_path = self._get_project_config_path(project)
        config = self.get_project_config(project)
        self._ensure_external_access_migrated(project, config)
        config = self.get_project_config(project)

        if "databases" not in config:
            config["databases"] = {}
        if database not in config["databases"]:
            config["databases"][database] = {}

        config["databases"][database]["external_access"] = bool(enabled)

        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            json.dump(config, f, indent=2)
        return True

    def ensure_database_external_access_default(self, project: str, database: str, enabled: bool) -> None:
        """Set external access default only when no explicit setting exists.

        Currently unused; kept intentionally as a non-security-sensitive helper.
        """
        config = self.get_project_config(project)
        self._ensure_external_access_migrated(project, config)
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        if "external_access" in db_config:
            return
        self.set_database_external_access(project, database, enabled)

    def _ensure_external_access_migrated(self, project: str, config: dict) -> None:
        """Preserve legacy external-access behavior for pre-existing databases.

        Existing databases without an explicit setting must keep external
        access enabled. Newly discovered databases after this migration must
        default to disabled. We mark the project as migrated and explicitly
        write enabled for all currently known database files without a setting.
        """
        if config.get("_external_access_migrated"):
            return
        project_dir = self.data_dir / project
        if not project_dir.exists():
            return
        databases = config.setdefault("databases", {})
        for db_path in project_dir.glob("*.duckdb"):
            name = db_path.stem
            db_cfg = databases.setdefault(name, {})
            if "external_access" not in db_cfg:
                db_cfg["external_access"] = True
        config["_external_access_migrated"] = True
        self._write_project_config(project, config)

    def remove_database_password(self, project: str, database: str) -> bool:
        """Remove the password hashes for a database.

        Only the ``*_password_hash`` entries are removed; other per-database
        settings such as the write-protection flag stay untouched.  Returns
        True if a hash was removed, False if the database had no stored
        credentials (or the project config does not exist).
        """
        config = self.get_project_config(project)
        db_config = config.get("databases", {}).get(database, {})
        removed = False
        for key in ("read_password_hash", "write_password_hash"):
            if key in db_config:
                db_config.pop(key, None)
                removed = True
        if not removed:
            return False
        self._write_project_config(project, config)
        return True

    def remove_database_config_entry(self, project: str, database: str) -> bool:
        """Remove a database's complete config entry.

        Used when a database is deleted (moved to trash) so no credentials
        or flags for the deleted database survive in the project config.
        Returns True if the entry existed and was removed.
        """
        config = self.get_project_config(project)
        databases = config.get("databases", {})
        if database not in databases:
            return False
        del databases[database]
        if not databases:
            self._get_project_config_path(project).unlink(missing_ok=True)
        else:
            config["databases"] = databases
            config_path = self._get_project_config_path(project)
            config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(config_path, "w") as f:
                json.dump(config, f, indent=2)
        return True

    def _write_project_config(self, project: str, config: dict) -> None:
        """Persist a project config, dropping it when fully empty."""
        databases = config.get("databases", {})
        # Remove empty per-database entries (only non-config settings like
        # write_protected keep an entry alive).
        for name in list(databases):
            if not databases[name]:
                del databases[name]
        if not databases:
            # An empty .project.json is indistinguishable from a missing one.
            self._get_project_config_path(project).unlink(missing_ok=True)
        else:
            config["databases"] = databases
            config_path = self._get_project_config_path(project)
            config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(config_path, "w") as f:
                json.dump(config, f, indent=2)
