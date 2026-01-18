"""Database connection and utility functions."""
import os
import hashlib
from datetime import datetime as dt
import mysql.connector  # type: ignore
from contextlib import contextmanager
from typing import Optional, Dict, List, Tuple
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Database:
    """Database connection handler."""

    def __init__(self, connection_string: Optional[str] = None, **kwargs):  # noqa: ARG002
        """
        Initialize database connection.

        Args:
            connection_string: MySQL connection string (not used, kept for compatibility)
            **kwargs: MySQL connection parameters (host, port, database, user, password)
        """
        if kwargs:
            self.conn_params = kwargs
        else:
            self.conn_params = self._build_connection_params()
        self._conn = None

    def _build_connection_params(self) -> Dict[str, str]:
        """Build connection parameters from environment variables."""
        host = os.getenv("DB_HOST", "localhost")
        port = int(os.getenv("DB_PORT", "3306"))
        database = os.getenv("DB_NAME")
        user = os.getenv("DB_USER")
        password = os.getenv("DB_PASSWORD")

        if not database or not user or not password:
            raise ValueError(
                "Database credentials not provided. Set DB_NAME, DB_USER, and DB_PASSWORD "
                "environment variables or provide connection parameters."
            )

        return {
            "host": host,
            "port": port,
            "database": database,
            "user": user,
            "password": password
        }

    @contextmanager
    def connection(self):
        """Context manager for database connection."""
        conn = mysql.connector.connect(**self.conn_params)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, query: str, params: Optional[Tuple] = None) -> List[Tuple]:
        """
        Execute a query and return results.

        Args:
            query: SQL query string
            params: Query parameters

        Returns:
            List of result tuples
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                return cur.fetchall()

    def execute_one(self, query: str, params: Optional[Tuple] = None) -> Optional[Tuple]:
        """
        Execute a query and return first result.

        Args:
            query: SQL query string
            params: Query parameters

        Returns:
            First result tuple or None
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                return cur.fetchone()

    def execute_many(self, query: str, params_list: List[Tuple]) -> None:
        """
        Execute a query with multiple parameter sets.

        Args:
            query: SQL query string with placeholders
            params_list: List of parameter tuples
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(query, params_list)

    def get_or_create_author(self, name: str, email: str) -> int:
        """
        Get or create an author and return their ID.

        Args:
            name: Author name
            email: Author email

        Returns:
            Author ID
        """
        # Try to get existing author
        result = self.execute_one(
            "SELECT id FROM author WHERE name = %s AND email = %s",
            (name, email)
        )

        if result:
            return result[0]

        # Create new author
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO author (name, email) VALUES (%s, %s)",
                    (name, email)
                )
                return cur.lastrowid

    def get_or_create_repository(
        self,
        name: str,
        commercial_name: Optional[str] = None,
        description: Optional[str] = None,
        remote_origin: Optional[str] = None,
        default_branch: Optional[str] = None
    ) -> int:
        """
        Get or create a repository and return its ID.

        Args:
            name: Repository name
            commercial_name: Commercial name
            description: Description
            remote_origin: Remote origin URL
            default_branch: Default branch name

        Returns:
            Repository ID
        """
        # Try to get existing repository
        result = self.execute_one(
            "SELECT id FROM repository WHERE name = %s",
            (name,)
        )

        if result:
            repo_id = result[0]
            # Update fields if provided
            if commercial_name or description or remote_origin or default_branch:
                self.execute(
                    """UPDATE repository
                       SET commercial_name = COALESCE(%s, commercial_name),
                           description = COALESCE(%s, description),
                           remote_origin = COALESCE(%s, remote_origin),
                           default_branch = COALESCE(%s, default_branch),
                           updated_at = CURRENT_TIMESTAMP
                       WHERE id = %s""",
                    (commercial_name, description, remote_origin, default_branch, repo_id)
                )
            return repo_id

        # Create new repository
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO repository (name, commercial_name, description, remote_origin, default_branch)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (name, commercial_name, description, remote_origin, default_branch)
                )
                return cur.lastrowid

    def get_last_commit_date(self, repository_id: int) -> Optional[dt]:
        """
        Get the date of the last commit for a repository.

        Args:
            repository_id: Repository ID

        Returns:
            Last commit date as datetime, or None if no commits exist
        """
        result = self.execute_one(
            """SELECT MAX(c.commit_date)
               FROM commit c
               JOIN commit_branch cb ON cb.commit_id = c.id
               JOIN branch b ON b.id = cb.branch_id
               WHERE b.repository_id = %s""",
            (repository_id,)
        )

        if result and result[0]:
            return result[0]
        return None

    def get_existing_branches(self, repository_id: int) -> Dict[str, int]:
        """
        Get all existing branches for a repository.

        Args:
            repository_id: Repository ID

        Returns:
            Dictionary mapping branch names to branch IDs
        """
        results = self.execute(
            "SELECT id, name FROM branch WHERE repository_id = %s",
            (repository_id,)
        )
        return {name: branch_id for branch_id, name in results}

    def get_branch_last_commit_date(self, branch_id: int) -> Optional[dt]:
        """
        Get the date of the last commit for a branch.

        Args:
            branch_id: Branch ID

        Returns:
            Last commit date as datetime, or None if no commits exist
        """
        result = self.execute_one(
            """SELECT MAX(c.commit_date)
               FROM commit c
               JOIN commit_branch cb ON cb.commit_id = c.id
               WHERE cb.branch_id = %s""",
            (branch_id,)
        )

        if result and result[0]:
            return result[0]
        return None

    def get_branch_last_update(self, branch_id: int) -> Optional[dt]:
        """
        Get the last update timestamp for a branch.

        Args:
            branch_id: Branch ID

        Returns:
            Last update timestamp, or None
        """
        result = self.execute_one(
            "SELECT updated_at FROM branch WHERE id = %s",
            (branch_id,)
        )

        if result and result[0]:
            return result[0]
        return None

    def get_or_create_file(self, repository_id: int, path: str) -> int:
        """
        Get or create a file and return its ID.

        Args:
            repository_id: Repository ID
            path: File path

        Returns:
            File ID
        """
        # Calculate path hash for unique constraint
        path_hash = hashlib.sha256(path.encode('utf-8')).hexdigest()

        # Extract extension
        extension = None
        if "." in path:
            parts = path.rsplit(".", 1)
            if len(parts) == 2 and len(parts[1]) <= 20:
                extension = parts[1]

        # Try to get existing file using path_hash for faster lookup
        result = self.execute_one(
            "SELECT id FROM file WHERE repository_id = %s AND path_hash = %s",
            (repository_id, path_hash)
        )

        if result:
            return result[0]

        # Create new file
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO file (repository_id, path, path_hash, extension) VALUES (%s, %s, %s, %s)",
                    (repository_id, path, path_hash, extension)
                )
                return cur.lastrowid
