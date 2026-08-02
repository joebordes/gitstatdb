"""Anonymizer for git repository data."""
import hashlib
import os
import re
import secrets
from typing import Dict, List, Optional, Tuple
from .git_collector import Commit, Branch, Tag, Author


class Anonymizer:
    """Anonymizes Git objects using salted SHA-256 hashes to protect developer privacy."""

    def __init__(self, salt: str, default_branch: Optional[str] = None):
        """
        Initialize Anonymizer.

        Args:
            salt: Salt for hashing
            default_branch: Default branch name of the repository (to preserve it)
        """
        self.salt = salt
        self.default_branch = default_branch
        self.author_map: Dict[Tuple[str, str], Author] = {}
        self.commit_map: Dict[str, str] = {}
        self.branch_map: Dict[str, str] = {}
        self.tag_map: Dict[str, str] = {}

    def anonymize_author(self, author: Optional[Author]) -> Optional[Author]:
        """Anonymize Author name and email."""
        if not author:
            return None
        key = (author.name, author.email)
        if key not in self.author_map:
            # Hash name
            h_name = hashlib.sha256((author.name + self.salt).encode("utf-8")).hexdigest()[:8]
            anon_name = f"dev_{h_name}"
            # Hash email
            h_email = hashlib.sha256((author.email + self.salt).encode("utf-8")).hexdigest()[:16]
            anon_email = f"{h_email}@anonymized.local"
            self.author_map[key] = Author(name=anon_name, email=anon_email)
        return self.author_map[key]

    def anonymize_commit_hash(self, commit_hash: str) -> str:
        """Anonymize a commit hash."""
        if not commit_hash:
            return commit_hash
        if commit_hash not in self.commit_map:
            h = hashlib.sha256((commit_hash + self.salt).encode("utf-8")).hexdigest()
            self.commit_map[commit_hash] = h
        return self.commit_map[commit_hash]

    def anonymize_branch_name(self, branch_name: str) -> str:
        """Anonymize a branch name unless it is a protected default/trunk branch."""
        if not branch_name:
            return branch_name
        is_protected = branch_name in ("main", "master", "develop", "trunk")
        if self.default_branch and branch_name == self.default_branch:
            is_protected = True

        if is_protected:
            return branch_name

        if branch_name not in self.branch_map:
            h = hashlib.sha256((branch_name + self.salt).encode("utf-8")).hexdigest()[:8]
            self.branch_map[branch_name] = f"branch_{h}"
        return self.branch_map[branch_name]

    def anonymize_tag_name(self, tag_name: str) -> str:
        """Anonymize a tag name unless it looks like a standard version number."""
        if not tag_name:
            return tag_name
        # Keep version-like tags (e.g., v1.0, 2.3.4)
        if re.match(r"^v?(\d+\.)*\d+$", tag_name):
            return tag_name

        if tag_name not in self.tag_map:
            h = hashlib.sha256((tag_name + self.salt).encode("utf-8")).hexdigest()[:8]
            self.tag_map[tag_name] = f"tag_{h}"
        return self.tag_map[tag_name]

    def anonymize_commit(self, commit: Commit) -> Commit:
        """Anonymize a Commit object."""
        anon_parents = [self.anonymize_commit_hash(p) for p in commit.parent_hashes]
        return Commit(
            hash=self.anonymize_commit_hash(commit.hash),
            author=self.anonymize_author(commit.author),
            committer=self.anonymize_author(commit.committer),
            message="Commit message anonymized",
            author_date=commit.author_date,
            commit_date=commit.commit_date,
            parent_hashes=anon_parents,
            files_changed=commit.files_changed,
            insertions=commit.insertions,
            deletions=commit.deletions,
            is_merge=commit.is_merge,
            is_revert=commit.is_revert,
            file_changes=commit.file_changes
        )

    def anonymize_branch(self, branch: Branch) -> Branch:
        """Anonymize a Branch object."""
        anon_hashes = [self.anonymize_commit_hash(h) for h in branch.commit_hashes]
        return Branch(
            name=self.anonymize_branch_name(branch.name),
            commit_hashes=anon_hashes,
            is_default=branch.is_default,
            is_deleted=branch.is_deleted,
            deletion_date=branch.deletion_date
        )

    def anonymize_tag(self, tag: Tag) -> Tag:
        """Anonymize a Tag object."""
        return Tag(
            name=self.anonymize_tag_name(tag.name),
            commit_hash=self.anonymize_commit_hash(tag.commit_hash),
            author=self.anonymize_author(tag.author) if tag.author else None,
            message="Tag message anonymized" if tag.message else None,
            tag_date=tag.tag_date,
            is_annotated=tag.is_annotated
        )


def get_anonymization_salt(repo_path: str) -> str:
    """
    Get or create a persistent salt for anonymization.

    Checks:
    1. GITSTATDB_SALT env variable
    2. .git/gitstatdb_salt file (created if missing)
    3. Fallback to deterministic hash of the repo directory name
    """
    env_salt = os.getenv("GITSTATDB_SALT")
    if env_salt:
        return env_salt

    git_dir = os.path.join(repo_path, ".git")
    if os.path.isdir(git_dir):
        salt_file = os.path.join(git_dir, "gitstatdb_salt")
        if os.path.exists(salt_file):
            try:
                with open(salt_file, "r") as f:
                    return f.read().strip()
            except Exception:
                pass

        # Generate and save a new salt
        new_salt = secrets.token_hex(16)
        try:
            with open(salt_file, "w") as f:
                f.write(new_salt)
            return new_salt
        except Exception:
            pass

    # Fallback to deterministic repository name hash
    return hashlib.sha256(os.path.basename(os.path.abspath(repo_path)).encode("utf-8")).hexdigest()
