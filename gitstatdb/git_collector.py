"""Git repository data collector."""
import os
import re
import subprocess
import datetime
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass


@dataclass
class Author:
    """Author information."""
    name: str
    email: str


@dataclass
class Commit:
    """Commit information."""
    hash: str
    author: Author
    committer: Author
    message: str
    author_date: datetime.datetime
    commit_date: datetime.datetime
    parent_hashes: List[str]
    files_changed: int
    insertions: int
    deletions: int
    is_merge: bool
    is_revert: bool
    file_changes: List[Dict[str, any]]  # List of file change dicts


@dataclass
class Branch:
    """Branch information."""
    name: str
    commit_hashes: List[str]
    is_default: bool
    is_deleted: bool = False
    deletion_date: Optional[datetime.datetime] = None


@dataclass
class Tag:
    """Tag information."""
    name: str
    commit_hash: str
    author: Optional[Author] = None
    message: Optional[str] = None
    tag_date: Optional[datetime.datetime] = None
    is_annotated: bool = False


class GitCollector:
    """Collects data from a git repository."""

    def __init__(self, repo_path: str):
        """
        Initialize git collector.

        Args:
            repo_path: Path to git repository
        """
        self.repo_path = os.path.abspath(repo_path)
        if not os.path.isdir(os.path.join(self.repo_path, ".git")):
            raise ValueError(f"Not a git repository: {self.repo_path}")

    def _run_git(self, cmd: List[str], cwd: Optional[str] = None, quiet: bool = False) -> str:
        """
        Run a git command and return output.

        Args:
            cmd: Git command as list of strings
            cwd: Working directory (default: self.repo_path)
            quiet: If True, suppress error output

        Returns:
            Command output as string
        """
        if cwd is None:
            cwd = self.repo_path

        try:
            if quiet:
                # For quiet mode, redirect stderr to DEVNULL
                result = subprocess.run(
                    ["git"] + cmd,
                    cwd=cwd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    check=True
                )
            else:
                # For normal mode, capture both stdout and stderr
                result = subprocess.run(
                    ["git"] + cmd,
                    cwd=cwd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=True
                )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            if quiet:
                raise RuntimeError(f"Git command failed: {' '.join(cmd)}")
            raise RuntimeError(f"Git command failed: {' '.join(cmd)}\nError: {e.stderr}")

    def get_repository_info(self) -> Dict[str, any]:
        """
        Get repository information.

        Returns:
            Dictionary with repository information
        """
        name = os.path.basename(self.repo_path.rstrip("/"))

        # Get remote origin
        remote_origin = None
        try:
            remote_origin = self._run_git(["config", "--get", "remote.origin.url"])
        except RuntimeError:
            pass

        # Get default branch
        default_branch = None
        try:
            default_branch = self._run_git(["symbolic-ref", "--short", "HEAD"])
        except RuntimeError:
            pass

        # Get first commit date (creation date)
        creation_date = None
        creation_author = None
        try:
            first_commit = self._run_git(["rev-list", "--max-count=1", "--reverse", "HEAD"])
            if first_commit:
                commit_info = self._get_commit_info(first_commit)
                if commit_info:
                    creation_date = commit_info.author_date
                    creation_author = commit_info.author
        except RuntimeError:
            pass

        return {
            "name": name,
            "remote_origin": remote_origin,
            "default_branch": default_branch,
            "creation_date": creation_date,
            "creation_author": creation_author,
        }

    def _get_commit_info(self, commit_hash: str) -> Optional[Commit]:
        """
        Get detailed information about a commit.

        Args:
            commit_hash: Commit hash

        Returns:
            Commit object or None
        """
        try:
            # Get commit details
            format_str = (
                "%H%n"  # hash
                "%an%n"  # author name
                "%ae%n"  # author email
                "%cn%n"  # committer name
                "%ce%n"  # committer email
                "%at%n"  # author date (unix timestamp)
                "%ct%n"  # commit date (unix timestamp)
                "%P%n"  # parent hashes
                "%s%n"  # subject
                "%b"  # body
            )

            output = self._run_git(["show", "-s", f"--format={format_str}", commit_hash])
            lines = output.split("\n")

            if len(lines) < 9:
                return None

            hash_val = lines[0]
            author_name = lines[1]
            author_email = lines[2]
            committer_name = lines[3]
            committer_email = lines[4]
            author_timestamp = int(lines[5])
            commit_timestamp = int(lines[6])
            parent_hashes = lines[7].split() if lines[7] else []
            subject = lines[8] if len(lines) > 8 else ""
            body = "\n".join(lines[9:]) if len(lines) > 9 else ""
            message = f"{subject}\n{body}".strip()

            author = Author(name=author_name, email=author_email)
            committer = Author(name=committer_name, email=committer_email)

            is_merge = len(parent_hashes) > 1

            # Get file changes
            file_changes = self._get_commit_file_changes(commit_hash)
            files_changed = len(file_changes)
            insertions = sum(fc.get("insertions", 0) for fc in file_changes)
            deletions = sum(fc.get("deletions", 0) for fc in file_changes)

            is_revert = message.lower().startswith("revert")

            return Commit(
                hash=hash_val,
                author=author,
                committer=committer,
                message=message,
                author_date=datetime.datetime.fromtimestamp(author_timestamp),
                commit_date=datetime.datetime.fromtimestamp(commit_timestamp),
                parent_hashes=parent_hashes,
                files_changed=files_changed,
                insertions=insertions,
                deletions=deletions,
                is_merge=is_merge,
                is_revert=is_revert,
                file_changes=file_changes
            )
        except (RuntimeError, ValueError, IndexError) as e:
            print(f"Warning: Failed to get commit info for {commit_hash}: {e}")
            return None

    def _get_commit_file_changes(self, commit_hash: str) -> List[Dict[str, any]]:
        """
        Get file changes for a commit.

        Args:
            commit_hash: Commit hash

        Returns:
            List of file change dictionaries
        """
        file_changes = []

        try:
            # Get name-status and numstat combined
            # First get status to determine change types accurately
            status_output = self._run_git(["diff-tree", "--name-status", "--root", "-r", commit_hash])
            status_map = {}

            for line in status_output.split("\n"):
                if not line.strip():
                    continue
                parts = line.split("\t")
                if len(parts) >= 2:
                    status = parts[0]
                    path = parts[1]
                    old_path = parts[2] if len(parts) > 2 else None
                    status_map[path] = (status, old_path)

            # Get numstat for insertions/deletions
            numstat_output = self._run_git(["diff-tree", "--numstat", "--root", "-r", commit_hash])

            for line in numstat_output.split("\n"):
                if not line.strip():
                    continue

                parts = line.split("\t")
                if len(parts) >= 3:
                    insertions = int(parts[0]) if parts[0] != "-" else 0
                    deletions = int(parts[1]) if parts[1] != "-" else 0
                    path = parts[2]

                    # Get change type from status
                    change_type = "modified"
                    old_path = None

                    if path in status_map:
                        status, old_path = status_map[path]
                        # Status codes: A=added, D=deleted, M=modified, R=renamed, C=copied
                        if status.startswith("A"):
                            change_type = "added"
                        elif status.startswith("D"):
                            change_type = "deleted"
                        elif status.startswith("M"):
                            change_type = "modified"
                        elif status.startswith("R") or status.startswith("C"):
                            change_type = "renamed" if status.startswith("R") else "copied"
                            # old_path should be in status_map
                    else:
                        # Fallback: infer from insertions/deletions
                        if insertions > 0 and deletions == 0:
                            change_type = "added"
                        elif deletions > 0 and insertions == 0:
                            change_type = "deleted"

                    file_changes.append({
                        "path": path,
                        "old_path": old_path,
                        "change_type": change_type,
                        "insertions": insertions,
                        "deletions": deletions,
                    })
        except RuntimeError:
            pass

        return file_changes

    def get_all_commits(self, branch: Optional[str] = None, since_date: Optional[datetime.datetime] = None) -> List[Commit]:
        """
        Get all commits from repository or a specific branch.

        Args:
            branch: Branch name (None for all branches)
            since_date: Only get commits since this date (for incremental updates)

        Returns:
            List of Commit objects
        """
        commits = []

        try:
            # Build rev-list command
            cmd = ["rev-list"]

            # Add date filter if provided
            if since_date:
                # Format date as YYYY-MM-DD HH:MM:SS for git
                date_str = since_date.strftime("%Y-%m-%d %H:%M:%S")
                cmd.extend(["--since", date_str])

            # Add branch or all branches
            if branch:
                cmd.append(branch)
            else:
                cmd.append("--all")

            commit_hashes = self._run_git(cmd).split("\n")
            commit_hashes = [h.strip() for h in commit_hashes if h.strip()]

            for commit_hash in commit_hashes:
                commit = self._get_commit_info(commit_hash)
                if commit:
                    # Double-check date filter (git --since can be imprecise)
                    if since_date and commit.commit_date <= since_date:
                        continue
                    commits.append(commit)
        except RuntimeError as e:
            print(f"Warning: Failed to get commits: {e}")

        return commits

    def get_all_branches(self, fetch_remotes: bool = True) -> List[Branch]:
        """
        Get all branches (local and remote).

        Args:
            fetch_remotes: If True, fetch remote updates before listing branches

        Returns:
            List of Branch objects
        """
        branches = []

        try:
            # Fetch remote updates to get latest branch state
            if fetch_remotes:
                try:
                    self._run_git(["fetch", "--prune", "--quiet"], quiet=True)
                except RuntimeError:
                    # If fetch fails (e.g., no remote), continue anyway
                    pass

            # Get all branch refs (both local and remote)
            output = self._run_git(["for-each-ref", "--format=%(refname:short)|%(objectname)", "refs/heads/", "refs/remotes/"])

            default_branch = None
            try:
                default_branch = self._run_git(["symbolic-ref", "--short", "HEAD"])
            except RuntimeError:
                pass

            seen_branches = set()

            for line in output.split("\n"):
                if not line.strip() or "|" not in line:
                    continue

                refname, commit_hash = line.split("|", 1)

                # Handle remote tracking branches
                # Extract branch name from remote ref (e.g., "origin/feature" -> "feature")
                if "/" in refname:
                    # This is a remote branch (e.g., "origin/feature" or "remotes/origin/feature")
                    parts = refname.split("/")
                    # Skip "origin", "remotes", etc. and get the actual branch name
                    branch_name = "/".join(parts[1:]) if len(parts) > 1 else refname

                    # Skip if we already have a local branch with the same name
                    if branch_name in seen_branches:
                        continue
                else:
                    # This is a local branch
                    branch_name = refname

                seen_branches.add(branch_name)
                refname = branch_name  # Use normalized branch name

                # Get all commits for this branch
                try:
                    commit_hashes = self._run_git(["rev-list", commit_hash]).split("\n")
                    commit_hashes = [h.strip() for h in commit_hashes if h.strip()]
                except RuntimeError:
                    commit_hashes = []

                is_default = (refname == default_branch)

                branches.append(Branch(
                    name=refname,
                    commit_hashes=commit_hashes,
                    is_default=is_default
                ))
        except RuntimeError as e:
            print(f"Warning: Failed to get branches: {e}")

        return branches

    def get_total_files_count(self) -> int:
        """
        Get the total number of files in the repository at HEAD.

        Uses: git ls-tree -r HEAD --name-only | wc -l

        Returns:
            Total number of files (0 if error occurs)
        """
        try:
            # Get list of all files in HEAD
            files_output = self._run_git(["ls-tree", "-r", "HEAD", "--name-only"], quiet=True)
            # Count non-empty lines
            file_count = len([line for line in files_output.split("\n") if line.strip()])
            return file_count
        except Exception:
            # Return 0 if git command fails (e.g., empty repo, no HEAD)
            return 0

    def get_deleted_branches_from_git(self) -> List[str]:
        """
        Get list of deleted branch names using 'git branch -vv' and filtering for ": gone]".

        This command shows local branches whose remote tracking branches have been deleted.
        After 'git fetch --prune', branches that track deleted remote branches will show as ": gone]".
        Equivalent to: git branch -vv | grep ": gone]"

        Returns:
            List of deleted branch names
        """
        deleted_branches = []

        try:
            # Run git branch -vv to get verbose branch info with tracking info
            # This shows branches with their remote tracking information
            output = self._run_git(["branch", "-vv"], quiet=True)

            for line in output.split("\n"):
                if not line.strip():
                    continue

                # Check if this line contains ": gone]" which indicates the remote branch is gone
                if ": gone]" in line:
                    # Extract branch name from the line
                    # Format: "* branch-name  <hash> [origin/branch-name: gone]"
                    # or: "  branch-name  <hash> [origin/branch-name: gone]"
                    # The branch name is the first token (after removing '*' if present)
                    parts = line.strip().split()
                    if parts:
                        # Remove the '*' if present (indicates current branch)
                        branch_name = parts[0].lstrip('*').strip()
                        if branch_name and branch_name not in deleted_branches:
                            deleted_branches.append(branch_name)
        except RuntimeError:
            # If command fails, return empty list
            pass

        return deleted_branches

    def get_all_tags(self) -> List[Tag]:
        """
        Get all tags.

        Returns:
            List of Tag objects
        """
        tags = []

        try:
            # Get all tag refs
            output = self._run_git(["for-each-ref", "--format=%(refname:short)|%(objectname)|%(objecttype)", "refs/tags/"])

            for line in output.split("\n"):
                if not line.strip() or "|" not in line:
                    continue

                parts = line.split("|")
                if len(parts) < 2:
                    continue

                tag_name = parts[0]
                object_hash = parts[1]
                object_type = parts[2] if len(parts) > 2 else "commit"

                is_annotated = (object_type == "tag")

                # Get commit hash (for annotated tags, need to resolve)
                if is_annotated:
                    try:
                        commit_hash = self._run_git(["rev-parse", f"{object_hash}^{{commit}}"])
                    except RuntimeError:
                        commit_hash = object_hash
                else:
                    commit_hash = object_hash

                # Get tag details
                author = None
                message = None
                tag_date = None

                if is_annotated:
                    try:
                        tag_info = self._run_git(["cat-file", "-p", object_hash])
                        # Parse tag info
                        for tag_line in tag_info.split("\n"):
                            if tag_line.startswith("tagger "):
                                # Parse tagger line: tagger Name <email> timestamp timezone
                                match = re.match(r"tagger (.+?) <(.+?)> (\d+) (.+)", tag_line)
                                if match:
                                    name, email, timestamp, _ = match.groups()
                                    author = Author(name=name, email=email)
                                    tag_date = datetime.datetime.fromtimestamp(int(timestamp))
                            elif tag_line == "":
                                # Empty line separates header from message
                                message_start = tag_info.find("\n\n", tag_info.find("tagger "))
                                if message_start != -1:
                                    message = tag_info[message_start + 2:].strip()
                    except RuntimeError:
                        pass

                tags.append(Tag(
                    name=tag_name,
                    commit_hash=commit_hash.strip(),
                    author=author,
                    message=message,
                    tag_date=tag_date,
                    is_annotated=is_annotated
                ))
        except RuntimeError as e:
            print(f"Warning: Failed to get tags: {e}")

        return tags
