"""Database inserter for git repository data."""
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime
import json
import hashlib
from .db import Database
from .git_collector import Commit, Branch, Tag, Author


class DatabaseInserter:
    """Inserts collected git data into the database."""

    # Batch size for database operations to avoid memory issues
    BATCH_SIZE = 4000

    def __init__(self, db: Database, anonymize: bool = False, anonymize_salt: Optional[str] = None):
        """
        Initialize database inserter.

        Args:
            db: Database instance
            anonymize: Whether to anonymize personal data
            anonymize_salt: Salt used for hashing anonymized fields
        """
        self.db = db
        self.anonymize = anonymize
        self.anonymize_salt = anonymize_salt or ""
        self.anonymizer = None
        self.author_cache: Dict[Tuple[str, str], int] = {}  # (name, email) -> id
        self.file_cache: Dict[Tuple[int, str], int] = {}  # (repo_id, path) -> id
        self.commit_cache: Dict[str, int] = {}  # hash -> id

    def _get_anonymizer(self, repository_id: int):
        """Lazy-initialize the Anonymizer helper."""
        if not self.anonymizer:
            from .anonymizer import Anonymizer
            default_branch = None
            res = self.db.execute_one("SELECT default_branch FROM repository WHERE id = %s", (repository_id,))
            if res:
                default_branch = res[0]
            self.anonymizer = Anonymizer(self.anonymize_salt, default_branch)
        return self.anonymizer

    def insert_repository(self, repo_info: Dict) -> int:
        """
        Insert repository and return its ID.

        Note: creation_date and creation_author_id are NOT set here.
        They will be set during statistics calculation from the first commit.

        Args:
            repo_info: Repository information dictionary

        Returns:
            Repository ID
        """
        # Don't set creation_date or creation_author_id here
        # They will be calculated from the first commit during statistics calculation
        repo_id = self.db.get_or_create_repository(
            name=repo_info["name"],
            commercial_name=repo_info.get("commercial_name"),
            description=repo_info.get("description"),
            remote_origin=repo_info.get("remote_origin"),
            default_branch=repo_info.get("default_branch")
        )

        return repo_id

    def _get_or_create_author(self, name: str, email: str) -> int:
        """
        Get or create author and cache the result.

        Args:
            name: Author name
            email: Author email

        Returns:
            Author ID
        """
        key = (name, email)
        if key not in self.author_cache:
            self.author_cache[key] = self.db.get_or_create_author(name, email)
        return self.author_cache[key]

    def _get_or_create_file(self, repository_id: int, path: str) -> int:
        """
        Get or create file and cache the result.

        Args:
            repository_id: Repository ID
            path: File path

        Returns:
            File ID
        """
        key = (repository_id, path)
        if key not in self.file_cache:
            self.file_cache[key] = self.db.get_or_create_file(repository_id, path)
        return self.file_cache[key]

    def _batch_create_files(self, repository_id: int, file_paths: set) -> None:
        """
        Batch create files in the database.

        Args:
            repository_id: Repository ID
            file_paths: Set of file paths to create
        """
        if not file_paths:
            return

        # Check which files already exist
        path_hashes = {hashlib.sha256(path.encode('utf-8')).hexdigest(): path for path in file_paths}
        existing_files = {}

        # Batch fetch existing files
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                for i in range(0, len(path_hashes), self.BATCH_SIZE):
                    hash_batch = list(path_hashes.keys())[i:i + self.BATCH_SIZE]
                    placeholders = ','.join(['%s'] * len(hash_batch))
                    cur.execute(
                        f"""SELECT id, path_hash, path FROM file
                            WHERE repository_id = %s AND path_hash IN ({placeholders})""",
                        (repository_id,) + tuple(hash_batch)
                    )
                    for file_id, path_hash, path in cur.fetchall():
                        existing_files[path_hash] = (file_id, path)

        # Prepare new files to insert
        new_files = []
        for path in file_paths:
            path_hash = hashlib.sha256(path.encode('utf-8')).hexdigest()
            if path_hash not in existing_files:
                # Extract extension
                extension = None
                if "." in path:
                    parts = path.rsplit(".", 1)
                    if len(parts) == 2 and len(parts[1]) <= 20:
                        extension = parts[1]
                new_files.append((repository_id, path, path_hash, extension))

        # Batch insert new files
        if new_files:
            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    for i in range(0, len(new_files), self.BATCH_SIZE):
                        batch = new_files[i:i + self.BATCH_SIZE]
                        cur.executemany(
                            "INSERT INTO file (repository_id, path, path_hash, extension) VALUES (%s, %s, %s, %s)",
                            batch
                        )
                    # Fetch IDs of newly inserted files
                    if new_files:
                        new_path_hashes = [f[2] for f in new_files]  # path_hash is at index 2
                        for i in range(0, len(new_path_hashes), self.BATCH_SIZE):
                            hash_batch = new_path_hashes[i:i + self.BATCH_SIZE]
                            placeholders = ','.join(['%s'] * len(hash_batch))
                            cur.execute(
                                f"""SELECT id, path_hash, path FROM file
                                    WHERE repository_id = %s AND path_hash IN ({placeholders})""",
                                (repository_id,) + tuple(hash_batch)
                            )
                            for file_id, path_hash, path in cur.fetchall():
                                existing_files[path_hash] = (file_id, path)

        # Populate cache
        for path in file_paths:
            path_hash = hashlib.sha256(path.encode('utf-8')).hexdigest()
            if path_hash in existing_files:
                file_id, _ = existing_files[path_hash]
                self.file_cache[(repository_id, path)] = file_id

    def insert_commits(self, repository_id: int, commits: List[Commit]) -> None:
        """
        Insert commits into database.

        Args:
            repository_id: Repository ID
            commits: List of Commit objects
        """
        if self.anonymize:
            anon = self._get_anonymizer(repository_id)
            commits = [anon.anonymize_commit(c) for c in commits]

        commit_data = []
        file_change_data = []

        # Collect unique authors first to batch create them
        unique_authors = set()
        for commit in commits:
            unique_authors.add((commit.author.name, commit.author.email))
            unique_authors.add((commit.committer.name, commit.committer.email))

        # Batch create missing authors
        for name, email in unique_authors:
            if (name, email) not in self.author_cache:
                self._get_or_create_author(name, email)

        # Collect all unique file paths first for batch creation
        unique_file_paths = set()
        for commit in commits:
            for fc in commit.file_changes:
                unique_file_paths.add(fc["path"])
                if fc.get("old_path"):
                    unique_file_paths.add(fc["old_path"])

        # Batch create all files
        self._batch_create_files(repository_id, unique_file_paths)

        for commit in commits:
            # Get author and committer IDs (now from cache)
            author_id = self._get_or_create_author(commit.author.name, commit.author.email)
            committer_id = self._get_or_create_author(commit.committer.name, commit.committer.email)

            # Prepare commit data - convert parent_hashes to JSON
            parent_hashes_json = None
            if commit.parent_hashes:
                parent_hashes_json = json.dumps(commit.parent_hashes)

            commit_data.append((
                commit.hash,
                author_id,
                committer_id,
                commit.message,
                commit.author_date,
                commit.commit_date,
                commit.insertions + commit.deletions,  # churn
                commit.files_changed,
                commit.insertions,
                commit.deletions,
                commit.is_merge,
                commit.is_revert,
                parent_hashes_json
            ))

            # Prepare file change data (files are now in cache from batch creation)
            for fc in commit.file_changes:
                file_id = self._get_or_create_file(repository_id, fc["path"])
                file_change_data.append({
                    "commit_hash": commit.hash,
                    "file_id": file_id,
                    "change_type": fc["change_type"],
                    "insertions": fc.get("insertions", 0),
                    "deletions": fc.get("deletions", 0),
                    "old_path": fc.get("old_path")
                })

        # Insert commits in batches to avoid memory issues
        if commit_data:
            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    # Process commits in chunks
                    for i in range(0, len(commit_data), self.BATCH_SIZE):
                        batch = commit_data[i:i + self.BATCH_SIZE]

                        # Batch insert commits using executemany
                        cur.executemany(
                            """INSERT INTO commit
                               (hash, author_id, committer_id, message, creation_date, commit_date,
                               churn, files_changed, insertions, deletions, is_merge, is_revert, parent_hashes)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                               ON DUPLICATE KEY UPDATE
                                   author_id = VALUES(author_id),
                                   committer_id = VALUES(committer_id),
                                   message = VALUES(message),
                                   creation_date = VALUES(creation_date),
                                   commit_date = VALUES(commit_date),
                                   churn = VALUES(churn),
                                   files_changed = VALUES(files_changed),
                                   insertions = VALUES(insertions),
                                   deletions = VALUES(deletions),
                                   is_merge = VALUES(is_merge),
                                   is_revert = VALUES(is_revert),
                                   parent_hashes = VALUES(parent_hashes)""",
                            batch
                        )

                    # Batch fetch ALL commit IDs after all inserts (much faster than per-batch)
                    commit_hashes = [data[0] for data in commit_data]
                    if commit_hashes:
                        # Process in chunks to avoid SQL parameter limits
                        for i in range(0, len(commit_hashes), self.BATCH_SIZE):
                            hash_batch = commit_hashes[i:i + self.BATCH_SIZE]
                            placeholders = ','.join(['%s'] * len(hash_batch))
                            cur.execute(
                                f"SELECT id, hash FROM commit WHERE hash IN ({placeholders})",
                                hash_batch
                            )
                            for commit_id, commit_hash in cur.fetchall():
                                self.commit_cache[commit_hash] = commit_id
                # Connection context manager commits automatically

        # Insert file changes in batches to avoid memory issues
        if file_change_data:
            # First, batch fetch any missing commit IDs (in chunks)
            missing_hashes = [fc["commit_hash"] for fc in file_change_data
                            if fc["commit_hash"] not in self.commit_cache]
            if missing_hashes:
                with self.db.connection() as conn:
                    with conn.cursor() as cur:
                        # Process missing hashes in chunks
                        for i in range(0, len(missing_hashes), self.BATCH_SIZE):
                            hash_batch = missing_hashes[i:i + self.BATCH_SIZE]
                            placeholders = ','.join(['%s'] * len(hash_batch))
                            cur.execute(
                                f"SELECT id, hash FROM commit WHERE hash IN ({placeholders})",
                                hash_batch
                            )
                            for commit_id, commit_hash in cur.fetchall():
                                self.commit_cache[commit_hash] = commit_id

            # Prepare batch insert data (only for file changes with valid commit IDs)
            batch_file_changes = []
            for fc in file_change_data:
                commit_id = self.commit_cache.get(fc["commit_hash"])
                if commit_id:
                    batch_file_changes.append((
                        commit_id,
                        fc["file_id"],
                        fc["change_type"],
                        fc["insertions"],
                        fc["deletions"],
                        fc.get("old_path")
                    ))

            # Batch insert file changes in chunks
            if batch_file_changes:
                with self.db.connection() as conn:
                    with conn.cursor() as cur:
                        for i in range(0, len(batch_file_changes), self.BATCH_SIZE):
                            batch = batch_file_changes[i:i + self.BATCH_SIZE]
                            cur.executemany(
                                """INSERT IGNORE INTO file_change
                                   (commit_id, file_id, change_type, insertions, deletions, old_path)
                                   VALUES (%s, %s, %s, %s, %s, %s)""",
                                batch
                            )
                # Connection context manager commits automatically

    def insert_branches(self, repository_id: int, branches: List[Branch], commits: List[Commit], mark_deleted: bool = True, collector = None) -> Dict[str, int]:
        """
        Insert branches and link them to commits.

        Args:
            repository_id: Repository ID
            branches: List of Branch objects
            commits: List of Commit objects (to get commit IDs)
            mark_deleted: If True, mark branches not in the list as deleted

        Returns:
            Dictionary mapping branch names to branch IDs
        """
        if self.anonymize:
            anon = self._get_anonymizer(repository_id)
            branches = [anon.anonymize_branch(b) for b in branches]
            commits = [anon.anonymize_commit(c) for c in commits]
            if collector:
                original_get = collector.get_deleted_branches_from_git
                def anon_get():
                    raw_branches = original_get()
                    return [anon.anonymize_branch_name(b) for b in raw_branches]
                collector.get_deleted_branches_from_git = anon_get

        branch_ids = {}
        commit_hash_to_id = {}

        # Get existing branches from database
        existing_branches = self.db.get_existing_branches(repository_id) if mark_deleted else {}

        # Build commit hash to ID mapping (batch fetch missing ones)
        missing_hashes = [c.hash for c in commits if c.hash not in self.commit_cache]
        if missing_hashes:
            # Batch fetch missing commit IDs
            placeholders = ','.join(['%s'] * len(missing_hashes))
            results = self.db.execute(
                f"SELECT id, hash FROM commit WHERE hash IN ({placeholders})",
                tuple(missing_hashes)
            )
            for commit_id, commit_hash in results:
                self.commit_cache[commit_hash] = commit_id

        # Build mapping from cache
        for commit in commits:
            commit_id = self.commit_cache.get(commit.hash)
            if commit_id:
                commit_hash_to_id[commit.hash] = commit_id

        # Track which branches we've seen
        seen_branch_names = set()

        # Prepare branch data
        branch_insert_data = []

        for branch in branches:
            seen_branch_names.add(branch.name)
            author_id = None
            creation_date = None

            # Get branch creation info from first commit
            if branch.commit_hashes:
                first_commit_hash = branch.commit_hashes[-1]  # Last in rev-list is first chronologically
                commit_obj = next((c for c in commits if c.hash == first_commit_hash), None)
                if commit_obj:
                    author_id = self._get_or_create_author(commit_obj.author.name, commit_obj.author.email)
                    creation_date = commit_obj.author_date

            # Don't calculate churn here - it's too slow. Will be calculated with SQL after insertion.
            # total_commits will also be recalculated in calculate_statistics()
            branch_insert_data.append((
                branch.name, repository_id, 0, 0, author_id,  # total_commits=0, churn=0 (temporary)
                creation_date, branch.is_default, branch.is_deleted
            ))

        # Batch insert branches (in chunks if needed)
        if branch_insert_data:
            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    # Process branches in chunks
                    for i in range(0, len(branch_insert_data), self.BATCH_SIZE):
                        batch = branch_insert_data[i:i + self.BATCH_SIZE]
                        cur.executemany(
                            """INSERT INTO branch
                               (name, repository_id, total_commits, churn, author_id, creation_date, is_default, deleted)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                               ON DUPLICATE KEY UPDATE
                                   total_commits = VALUES(total_commits),
                                   churn = VALUES(churn),
                                   author_id = COALESCE(VALUES(author_id), branch.author_id),
                                   creation_date = COALESCE(VALUES(creation_date), branch.creation_date),
                                   is_default = VALUES(is_default),
                                   updated_at = CURRENT_TIMESTAMP""",
                            batch
                        )
                # Connection context manager commits automatically

                    # Batch fetch branch IDs (in chunks if needed)
                    branch_names = [b.name for b in branches]
                    for i in range(0, len(branch_names), self.BATCH_SIZE):
                        name_batch = branch_names[i:i + self.BATCH_SIZE]
                        placeholders = ','.join(['%s'] * len(name_batch))
                        cur.execute(
                            f"""SELECT id, name FROM branch
                                WHERE repository_id = %s AND name IN ({placeholders})""",
                            (repository_id,) + tuple(name_batch)
                        )
                        for branch_id, branch_name in cur.fetchall():
                            branch_ids[branch_name] = branch_id

        # Process commit-branch links in batches - don't build huge list in memory
        # Process branches in chunks, generating and inserting links immediately
        # Commit after each batch to keep transaction size small
        batch_links = []
        for branch in branches:
            branch_id = branch_ids.get(branch.name)
            if branch_id:
                for commit_hash in branch.commit_hashes:
                    commit_id = commit_hash_to_id.get(commit_hash)
                    if commit_id:
                        batch_links.append((commit_id, branch_id))

                        # Insert and commit when batch is full
                        if len(batch_links) >= self.BATCH_SIZE:
                            with self.db.connection() as conn:
                                with conn.cursor() as cur:
                                    cur.executemany(
                                        """INSERT IGNORE INTO commit_branch (commit_id, branch_id)
                                           VALUES (%s, %s)""",
                                        batch_links
                                    )
                                # Connection context manager commits automatically
                            batch_links = []

        # Insert remaining links
        if batch_links:
            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    cur.executemany(
                        """INSERT IGNORE INTO commit_branch (commit_id, branch_id)
                           VALUES (%s, %s)""",
                        batch_links
                    )
                # Connection context manager commits automatically

        # Update branch churn using SQL (much faster than Python loop)
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE branch b
                    SET churn = (
                        SELECT COALESCE(SUM(c.insertions + c.deletions), 0)
                        FROM commit_branch cb
                        JOIN commit c ON c.id = cb.commit_id
                        WHERE cb.branch_id = b.id
                    )
                    WHERE b.repository_id = %s
                """, (repository_id,))
                # Connection context manager commits automatically

        # Mark deleted branches if requested
        if mark_deleted and existing_branches:
            deleted_branch_names = set(existing_branches.keys()) - seen_branch_names
            if deleted_branch_names:
                with self.db.connection() as conn:
                    with conn.cursor() as cur:
                        for branch_name in deleted_branch_names:
                            branch_id = existing_branches[branch_name]

                            # Try to get the merge commit date for this branch first
                            # (if the branch was merged, use the merge commit date)
                            deletion_date = self.db.get_branch_merge_commit_date(branch_id)

                            # If no merge commit found, use the last commit date in the branch
                            if not deletion_date:
                                deletion_date = self.db.get_branch_last_commit_date(branch_id)

                            # If still no date, use current timestamp as fallback
                            if deletion_date:
                                cur.execute(
                                    """UPDATE branch
                                       SET deleted = TRUE, deletion_date = %s, updated_at = CURRENT_TIMESTAMP
                                       WHERE id = %s AND deleted = FALSE""",
                                    (deletion_date, branch_id)
                                )
                            else:
                                cur.execute(
                                    """UPDATE branch
                                       SET deleted = TRUE, deletion_date = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                                       WHERE id = %s AND deleted = FALSE""",
                                    (branch_id,)
                                )
                        deleted_count = cur.rowcount
                        if deleted_count > 0:
                            print(f"Marked {deleted_count} branch(es) as deleted: {', '.join(sorted(deleted_branch_names))}")

            # After inserting branches and after --prune has been executed,
            # check git for branches marked as ": gone]" and update them
            if collector:
                try:
                    git_deleted_branches = collector.get_deleted_branches_from_git()

                    if git_deleted_branches:
                        # Get all branches from database for this repository (including already deleted ones)
                        all_db_branches = self.db.get_existing_branches(repository_id)
                        with self.db.connection() as conn:
                            with conn.cursor() as cur:
                                git_deleted_count = 0
                                for branch_name in git_deleted_branches:
                                    if branch_name in all_db_branches:
                                        branch_id = all_db_branches[branch_name]
                                        # Try to get the merge commit date for this branch first
                                        # (if the branch was merged, use the merge commit date)
                                        deletion_date = self.db.get_branch_merge_commit_date(branch_id)

                                        # If no merge commit found, use the last commit date in the branch
                                        if not deletion_date:
                                            deletion_date = self.db.get_branch_last_commit_date(branch_id)

                                        # Only mark as deleted if not already marked
                                        if deletion_date:
                                            cur.execute(
                                                """UPDATE branch
                                                   SET deleted = TRUE,
                                                       deletion_date = COALESCE(deletion_date, %s),
                                                       updated_at = CURRENT_TIMESTAMP
                                                   WHERE id = %s""",
                                                (deletion_date, branch_id)
                                            )
                                        else:
                                            cur.execute(
                                                """UPDATE branch
                                                   SET deleted = TRUE,
                                                       deletion_date = COALESCE(deletion_date, CURRENT_TIMESTAMP),
                                                       updated_at = CURRENT_TIMESTAMP
                                                   WHERE id = %s""",
                                                (branch_id,)
                                            )
                                        git_deleted_count += cur.rowcount

                                if git_deleted_count > 0:
                                    print(f"Marked {git_deleted_count} branch(es) as deleted from git (gone): {', '.join(sorted(git_deleted_branches))}")
                except Exception:
                    # If getting deleted branches from git fails, continue silently
                    # (this is a supplementary check, not critical)
                    pass

        return branch_ids

    def insert_tags(self, repository_id: int, tags: List[Tag], branch_ids: Dict[str, int]) -> None:
        """
        Insert tags into database.

        Args:
            repository_id: Repository ID
            tags: List of Tag objects
            branch_ids: Dictionary mapping branch names to branch IDs
        """
        if self.anonymize:
            anon = self._get_anonymizer(repository_id)
            tags = [anon.anonymize_tag(t) for t in tags]

        for tag in tags:
            # Get commit ID
            commit_id = self.commit_cache.get(tag.commit_hash)
            if not commit_id:
                result = self.db.execute_one("SELECT id FROM commit WHERE hash = %s", (tag.commit_hash,))
                if result:
                    commit_id = result[0]
                    self.commit_cache[tag.commit_hash] = commit_id
                else:
                    continue

            author_id = None
            if tag.author:
                author_id = self._get_or_create_author(tag.author.name, tag.author.email)

            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """INSERT INTO tag
                           (repository_id, name, commit_id, author_id, message, tag_date, is_annotated)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)
                           ON DUPLICATE KEY UPDATE
                               commit_id = VALUES(commit_id),
                               author_id = VALUES(author_id),
                               message = VALUES(message),
                               tag_date = VALUES(tag_date),
                               is_annotated = VALUES(is_annotated)""",
                        (repository_id, tag.name, commit_id, author_id, tag.message,
                         tag.tag_date, tag.is_annotated)
                    )

    def insert_merge_info(self, repository_id: int, commits: List[Commit], branch_ids: Dict[str, int]) -> None:
        """
        Insert merge information.

        Optimized version that pre-fetches commit-branch relationships and batch inserts.

        Args:
            repository_id: Repository ID
            commits: List of Commit objects
            branch_ids: Dictionary mapping branch names to branch IDs
        """
        if self.anonymize:
            anon = self._get_anonymizer(repository_id)
            commits = [anon.anonymize_commit(c) for c in commits]

        merge_commits = [c for c in commits if c.is_merge]
        if not merge_commits:
            return

        # Get all merge commit IDs
        merge_commit_ids = {}
        merge_commit_data = {}  # commit_id -> (commit_hash, commit_date, parent_hashes)

        # Collect all parent hashes we need to look up
        all_parent_hashes = set()

        for commit in merge_commits:
            commit_id = self.commit_cache.get(commit.hash)
            if not commit_id:
                result = self.db.execute_one("SELECT id FROM commit WHERE hash = %s", (commit.hash,))
                if result:
                    commit_id = result[0]
                else:
                    continue

            merge_commit_ids[commit.hash] = commit_id

            # Get parent hashes
            parent_hashes = commit.parent_hashes
            if not parent_hashes:
                # Try to get from database
                result = self.db.execute_one(
                    "SELECT parent_hashes FROM commit WHERE id = %s", (commit_id,)
                )
                if result and result[0]:
                    try:
                        parent_hashes = json.loads(result[0])
                    except (json.JSONDecodeError, TypeError):
                        parent_hashes = []

            if parent_hashes and len(parent_hashes) >= 2:
                merge_commit_data[commit_id] = (commit.hash, commit.commit_date, parent_hashes)
                all_parent_hashes.add(parent_hashes[0])
                all_parent_hashes.add(parent_hashes[1])

        if not all_parent_hashes:
            return

        # Pre-fetch all commit-branch relationships for parent commits in batches
        # This replaces the nested loop with individual queries
        commit_hash_to_branches: Dict[str, Set[int]] = {ph: set() for ph in all_parent_hashes}

        parent_hash_list = list(all_parent_hashes)
        for i in range(0, len(parent_hash_list), self.BATCH_SIZE):
            hash_batch = parent_hash_list[i:i + self.BATCH_SIZE]
            placeholders = ','.join(['%s'] * len(hash_batch))

            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""SELECT c.hash, cb.branch_id
                            FROM commit_branch cb
                            JOIN commit c ON c.id = cb.commit_id
                            WHERE c.hash IN ({placeholders})""",
                        tuple(hash_batch)
                    )
                    for commit_hash, branch_id in cur.fetchall():
                        if commit_hash in commit_hash_to_branches:
                            commit_hash_to_branches[commit_hash].add(branch_id)

        # Determine main/master branch IDs for heuristic
        main_branch_ids = set()
        for branch_name, branch_id in branch_ids.items():
            if branch_name in ["main", "master"]:
                main_branch_ids.add(branch_id)

        # Process merges and batch insert
        batch_merges = []
        for commit_id, (commit_hash, commit_date, parent_hashes) in merge_commit_data.items():
            parent1 = parent_hashes[0]
            parent2 = parent_hashes[1]

            parent1_branches = commit_hash_to_branches.get(parent1, set())
            parent2_branches = commit_hash_to_branches.get(parent2, set())

            # Heuristic: target is usually main/master, source is the other
            target_branch_id = None
            source_branch_id = None

            # Check if main/master is in parent1 branches
            for main_id in main_branch_ids:
                if main_id in parent1_branches:
                    target_branch_id = main_id
                    source_branch_id = next((b for b in parent2_branches if b != main_id), None)
                    break
                elif main_id in parent2_branches:
                    target_branch_id = main_id
                    source_branch_id = next((b for b in parent1_branches if b != main_id), None)
                    break

            # Fallback: use first branch as target
            if not target_branch_id and parent1_branches and parent2_branches:
                target_branch_id = next(iter(parent1_branches))
                source_branch_id = next((b for b in parent2_branches if b != target_branch_id),
                                       next(iter(parent2_branches)) if parent2_branches else None)

            if target_branch_id and source_branch_id:
                batch_merges.append((commit_id, source_branch_id, target_branch_id, commit_date))

        # Batch insert merges with commits after each batch
        for i in range(0, len(batch_merges), self.BATCH_SIZE):
            merge_batch = batch_merges[i:i + self.BATCH_SIZE]
            with self.db.connection() as conn:
                with conn.cursor() as cur:
                    cur.executemany(
                        """INSERT IGNORE INTO merge
                           (merge_commit_id, source_branch_id, target_branch_id, merge_date)
                           VALUES (%s, %s, %s, %s)""",
                        merge_batch
                    )
                # Connection context manager commits automatically

    def calculate_repository_statistics(self, repository_id: int, repo_path: Optional[str] = None) -> None:
        """
        Calculate and insert repository statistics only.

        Optimized version using separate subqueries instead of complex LEFT JOINs.
        Also updates repository creation_date and creation_author_id from the first commit.

        Args:
            repository_id: Repository ID
            repo_path: Optional path to git repository. If provided, total_files will be
                      calculated using git ls-tree instead of SQL query.
        """
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                # Update repository creation_date and creation_author_id from the first commit
                # This ensures they are always correct based on actual commit data
                # Get both values from the same commit (the one with the earliest commit_date)
                cur.execute(
                    """UPDATE repository r
                       INNER JOIN (
                           SELECT
                               b.repository_id,
                               c.commit_date as first_commit_date,
                               c.author_id as first_author_id
                           FROM commit c
                           INNER JOIN commit_branch cb ON cb.commit_id = c.id
                           INNER JOIN branch b ON b.id = cb.branch_id
                           WHERE b.repository_id = %s
                           ORDER BY c.commit_date ASC, c.id ASC
                           LIMIT 1
                       ) first_commit ON first_commit.repository_id = r.id
                       SET r.creation_date = first_commit.first_commit_date,
                           r.creation_author_id = first_commit.first_author_id
                       WHERE r.id = %s""",
                    (repository_id, repository_id)
                )
                # Get total_files count from git if repo_path is provided, otherwise use SQL
                total_files = None
                if repo_path:
                    try:
                        from .git_collector import GitCollector
                        collector = GitCollector(repo_path)
                        total_files = collector.get_total_files_count()
                    except Exception:
                        # If git command fails, fall back to SQL query
                        total_files = None

                # Repository statistics - using optimized subqueries
                # This avoids expensive COUNT(DISTINCT) across multiple LEFT JOINs
                # total_files is calculated from git if repo_path is provided, otherwise from SQL
                if total_files is not None:
                    # Use git-calculated value
                    cur.execute(
                        """INSERT INTO repository_statistics
                           (repository_id, total_commits, total_branches, total_tags, total_files,
                            total_churn, total_insertions, total_deletions, first_commit_date,
                            last_commit_date, active_authors_count)
                           SELECT
                               %s,
                               (SELECT COUNT(DISTINCT c.id)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT COUNT(*) FROM branch WHERE repository_id = %s),
                               (SELECT COUNT(*) FROM tag WHERE repository_id = %s),
                               %s,
                               COALESCE((SELECT SUM(c.churn)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               COALESCE((SELECT SUM(c.insertions)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               COALESCE((SELECT SUM(c.deletions)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               (SELECT MIN(c.commit_date)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT MAX(c.commit_date)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT COUNT(DISTINCT c.author_id)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s)
                           ON DUPLICATE KEY UPDATE
                               total_commits = VALUES(total_commits),
                               total_branches = VALUES(total_branches),
                               total_tags = VALUES(total_tags),
                               total_files = VALUES(total_files),
                               total_churn = VALUES(total_churn),
                               total_insertions = VALUES(total_insertions),
                               total_deletions = VALUES(total_deletions),
                               first_commit_date = VALUES(first_commit_date),
                               last_commit_date = VALUES(last_commit_date),
                               active_authors_count = VALUES(active_authors_count),
                               calculated_at = CURRENT_TIMESTAMP""",
                        (repository_id, repository_id, repository_id, repository_id, total_files,
                         repository_id, repository_id, repository_id, repository_id, repository_id, repository_id)
                    )
                else:
                    # Use SQL query (fallback when repo_path not provided or git command fails)
                    cur.execute(
                        """INSERT INTO repository_statistics
                           (repository_id, total_commits, total_branches, total_tags, total_files,
                            total_churn, total_insertions, total_deletions, first_commit_date,
                            last_commit_date, active_authors_count)
                           SELECT
                               %s,
                               (SELECT COUNT(DISTINCT c.id)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT COUNT(*) FROM branch WHERE repository_id = %s),
                               (SELECT COUNT(*) FROM tag WHERE repository_id = %s),
                               (SELECT count(DISTINCT fc.file_id)
                                  FROM file_change fc
                                  INNER JOIN commit c ON c.id = fc.commit_id
                                  INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                  INNER JOIN branch b ON b.id = cb.branch_id
                                  WHERE b.is_default = TRUE AND fc.change_type = 'added' and not exists (
                                    SELECT 1
                                     FROM file_change fc2
                                     INNER JOIN commit c2 ON c2.id = fc2.commit_id
                                     INNER JOIN commit_branch cb2 ON cb2.commit_id = c2.id
                                     INNER JOIN branch b2 ON b2.id = cb2.branch_id
                                     WHERE b2.is_default = TRUE AND fc2.file_id = fc.file_id
                                       AND fc2.change_type = 'deleted')
                               ),
                               COALESCE((SELECT SUM(c.churn)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               COALESCE((SELECT SUM(c.insertions)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               COALESCE((SELECT SUM(c.deletions)
                                         FROM commit c
                                         INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                         INNER JOIN branch b ON b.id = cb.branch_id
                                         WHERE b.repository_id = %s), 0),
                               (SELECT MIN(c.commit_date)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT MAX(c.commit_date)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s),
                               (SELECT COUNT(DISTINCT c.author_id)
                                FROM commit c
                                INNER JOIN commit_branch cb ON cb.commit_id = c.id
                                INNER JOIN branch b ON b.id = cb.branch_id
                                WHERE b.repository_id = %s)
                           ON DUPLICATE KEY UPDATE
                               total_commits = VALUES(total_commits),
                               total_branches = VALUES(total_branches),
                               total_tags = VALUES(total_tags),
                               total_files = VALUES(total_files),
                               total_churn = VALUES(total_churn),
                               total_insertions = VALUES(total_insertions),
                               total_deletions = VALUES(total_deletions),
                               first_commit_date = VALUES(first_commit_date),
                               last_commit_date = VALUES(last_commit_date),
                               active_authors_count = VALUES(active_authors_count),
                               calculated_at = CURRENT_TIMESTAMP""",
                        (repository_id, repository_id, repository_id, repository_id, repository_id,
                         repository_id, repository_id, repository_id, repository_id, repository_id, repository_id)
                    )

    def calculate_branch_statistics(self, branch_id: int) -> None:
        """
        Calculate and insert statistics for a specific branch.

        Optimized version using INNER JOINs and separate subquery for file count.

        Args:
            branch_id: Branch ID
        """
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                # Branch statistics - optimized with INNER JOINs and separate file count subquery
                cur.execute(
                    """INSERT INTO branch_statistics
                       (branch_id, total_commits, total_churn, total_insertions, total_deletions,
                        files_changed_count, first_commit_date, last_commit_date, cycle_time_seconds, review_time_seconds)
                       SELECT
                           %s,
                           COUNT(DISTINCT c.id),
                           COALESCE(SUM(c.churn), 0),
                           COALESCE(SUM(c.insertions), 0),
                           COALESCE(SUM(c.deletions), 0),
                           (SELECT COUNT(DISTINCT fc.file_id)
                            FROM commit_branch cb2
                            INNER JOIN commit c2 ON c2.id = cb2.commit_id
                            INNER JOIN file_change fc ON fc.commit_id = c2.id
                            WHERE cb2.branch_id = %s),
                           MIN(c.commit_date),
                           MAX(c.commit_date),
                           TIMESTAMPDIFF(SECOND, MIN(c.commit_date), (SELECT MAX(merge_date) FROM merge WHERE source_branch_id = %s)),
                           TIMESTAMPDIFF(SECOND, MAX(CASE WHEN c.is_merge = FALSE THEN c.commit_date ELSE NULL END), (SELECT MAX(merge_date) FROM merge WHERE source_branch_id = %s))
                       FROM commit_branch cb
                       INNER JOIN commit c ON c.id = cb.commit_id
                       WHERE cb.branch_id = %s
                       ON DUPLICATE KEY UPDATE
                           total_commits = VALUES(total_commits),
                           total_churn = VALUES(total_churn),
                           total_insertions = VALUES(total_insertions),
                           total_deletions = VALUES(total_deletions),
                           files_changed_count = VALUES(files_changed_count),
                           first_commit_date = VALUES(first_commit_date),
                           last_commit_date = VALUES(last_commit_date),
                           cycle_time_seconds = VALUES(cycle_time_seconds),
                           review_time_seconds = VALUES(review_time_seconds),
                           calculated_at = CURRENT_TIMESTAMP""",
                    (branch_id, branch_id, branch_id, branch_id, branch_id)
                )

    def calculate_statistics(self, repository_id: int, repo_path: Optional[str] = None) -> None:
        """
        Calculate and insert repository, branch, and author statistics.

        Optimized version using INNER JOINs and separate subqueries for file counts.

        Args:
            repository_id: Repository ID
            repo_path: Optional path to git repository. If provided, total_files will be
                      calculated using git ls-tree instead of SQL query.
        """
        # Calculate repository statistics
        self.calculate_repository_statistics(repository_id, repo_path)

        # Calculate all branch statistics for the repository
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                # Branch statistics - optimized with INNER JOINs and separate file count subquery
                # Using a derived table approach for better performance
                cur.execute(
                    """INSERT INTO branch_statistics
                       (branch_id, total_commits, total_churn, total_insertions, total_deletions,
                        files_changed_count, first_commit_date, last_commit_date, cycle_time_seconds, review_time_seconds)
                       SELECT
                           branch_stats.branch_id,
                           branch_stats.total_commits,
                           branch_stats.total_churn,
                           branch_stats.total_insertions,
                           branch_stats.total_deletions,
                           COALESCE(file_counts.files_changed_count, 0),
                           branch_stats.first_commit_date,
                           branch_stats.last_commit_date,
                           TIMESTAMPDIFF(SECOND, branch_stats.first_commit_date, branch_merges.max_merge_date) as cycle_time_seconds,
                           TIMESTAMPDIFF(SECOND, branch_stats.last_non_merge_date, branch_merges.max_merge_date) as review_time_seconds
                       FROM (
                           SELECT
                               cb.branch_id,
                               COUNT(DISTINCT c.id) as total_commits,
                               COALESCE(SUM(c.churn), 0) as total_churn,
                               COALESCE(SUM(c.insertions), 0) as total_insertions,
                               COALESCE(SUM(c.deletions), 0) as total_deletions,
                               MIN(c.commit_date) as first_commit_date,
                               MAX(c.commit_date) as last_commit_date,
                               MAX(CASE WHEN c.is_merge = FALSE THEN c.commit_date ELSE NULL END) as last_non_merge_date
                           FROM commit_branch cb
                           INNER JOIN commit c ON c.id = cb.commit_id
                           INNER JOIN branch b ON b.id = cb.branch_id
                           WHERE b.repository_id = %s
                           GROUP BY cb.branch_id
                       ) branch_stats
                       LEFT JOIN (
                           SELECT
                               cb.branch_id,
                               COUNT(DISTINCT fc.file_id) as files_changed_count
                           FROM commit_branch cb
                           INNER JOIN commit c ON c.id = cb.commit_id
                           INNER JOIN file_change fc ON fc.commit_id = c.id
                           INNER JOIN branch b ON b.id = cb.branch_id
                           WHERE b.repository_id = %s
                           GROUP BY cb.branch_id
                       ) file_counts ON file_counts.branch_id = branch_stats.branch_id
                       LEFT JOIN (
                           SELECT
                               source_branch_id,
                               MAX(merge_date) as max_merge_date
                           FROM merge
                           GROUP BY source_branch_id
                       ) branch_merges ON branch_merges.source_branch_id = branch_stats.branch_id
                       ON DUPLICATE KEY UPDATE
                           total_commits = VALUES(total_commits),
                           total_churn = VALUES(total_churn),
                           total_insertions = VALUES(total_insertions),
                           total_deletions = VALUES(total_deletions),
                           files_changed_count = VALUES(files_changed_count),
                           first_commit_date = VALUES(first_commit_date),
                           last_commit_date = VALUES(last_commit_date),
                           cycle_time_seconds = VALUES(cycle_time_seconds),
                           review_time_seconds = VALUES(review_time_seconds),
                           calculated_at = CURRENT_TIMESTAMP""",
                    (repository_id, repository_id)
                )

                # Author statistics per repository - already optimized with INNER JOINs
                cur.execute(
                    """INSERT INTO author_repository_statistics
                       (author_id, repository_id, total_commits, total_churn, total_insertions,
                        total_deletions, first_commit_date, last_commit_date)
                       SELECT
                           c.author_id,
                           %s,
                           COUNT(DISTINCT c.id),
                           COALESCE(SUM(c.churn), 0),
                           COALESCE(SUM(c.insertions), 0),
                           COALESCE(SUM(c.deletions), 0),
                           MIN(c.commit_date),
                           MAX(c.commit_date)
                       FROM commit c
                       INNER JOIN commit_branch cb ON cb.commit_id = c.id
                       INNER JOIN branch b ON b.id = cb.branch_id
                       WHERE b.repository_id = %s
                       GROUP BY c.author_id
                       ON DUPLICATE KEY UPDATE
                           total_commits = VALUES(total_commits),
                           total_churn = VALUES(total_churn),
                           total_insertions = VALUES(total_insertions),
                           total_deletions = VALUES(total_deletions),
                           first_commit_date = VALUES(first_commit_date),
                           last_commit_date = VALUES(last_commit_date),
                           calculated_at = CURRENT_TIMESTAMP""",
                    (repository_id, repository_id)
                )

    def do_denormalizations(self, repository_id: int) -> None:
        """
        Do denormalizations for the repository.
        """
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE commit c
                       INNER JOIN commit_branch cb ON cb.commit_id = c.id
                       INNER JOIN branch b ON b.id = cb.branch_id
                       SET c.is_in_default_branch = TRUE
                       WHERE b.repository_id = %s AND b.is_default = TRUE""",
                    (repository_id,)
                )

    def calculate_rework(self, repository_id: int, repo_path: str, window_days: int = 30, age_days: int = 30) -> Tuple[int, int, float]:
        """
        Calculate rework rate for the repository and store in rework_statistics.
        """
        import subprocess
        import re

        def git(args: List[str]) -> str:
            res = subprocess.run(["git"] + args, cwd=repo_path, capture_output=True, text=True)
            return res.stdout

        young = total = 0
        try:
            log_output = git(["log", f"--since={window_days} days ago", "--no-merges", "--pretty=%H %ct"])
            for entry in log_output.splitlines():
                if not entry.strip():
                    continue
                parts = entry.split()
                if len(parts) < 2:
                    continue
                sha, ts = parts[0], parts[1]
                deleted_at = int(ts)

                diff_tree = git(["diff-tree", "--no-commit-id", "--name-only", "-r", sha])
                for f in diff_tree.splitlines():
                    if not f.strip():
                        continue
                    diff = git(["diff", "-U0", f"{sha}^", sha, "--", f])
                    for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))?", diff, re.M):
                        start = int(m.group(1))
                        count = int(m.group(2) or 1)
                        if count == 0:
                            continue
                        blame = git(["blame", "--line-porcelain", f"-L{start},+{count}", f"{sha}^", "--", f])
                        for a in re.finditer(r"^author-time (\d+)", blame, re.M):
                            total += 1
                            if deleted_at - int(a.group(1)) < age_days * 86400:
                                young += 1
        except Exception as e:
            print(f"Error executing git commands for rework: {e}")

        rework_rate = float(young) / total if total > 0 else 0.0

        # Save to database
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO rework_statistics
                       (repository_id, window_days, age_days, total_deleted_lines, young_deleted_lines, rework_rate)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (repository_id, window_days, age_days, total, young, rework_rate)
                )
        return total, young, rework_rate
