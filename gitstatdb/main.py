"""Main entry point for gitstatdb."""
import argparse
import sys
from pathlib import Path

# Support both module and direct execution
try:
    from .db import Database
    from .git_collector import GitCollector
    from .inserter import DatabaseInserter
except ImportError:
    # Allow direct execution: python gitstatdb/main.py
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from gitstatdb.db import Database
    from gitstatdb.git_collector import GitCollector
    from gitstatdb.inserter import DatabaseInserter


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Import git repository history into database for reporting."
    )

    parser.add_argument(
        "repo_path",
        help="Path to git repository"
    )

    parser.add_argument(
        "--db-connection",
        help="MySQL connection string (not used, kept for compatibility. Use DB_NAME, DB_USER, DB_PASSWORD env vars)"
    )

    parser.add_argument(
        "--commercial-name",
        help="Commercial name for the repository"
    )

    parser.add_argument(
        "--description",
        help="Description of the repository"
    )

    parser.add_argument(
        "--skip-statistics",
        action="store_true",
        help="Skip calculating statistics tables"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )

    args = parser.parse_args()

    # Validate repository path
    repo_path = Path(args.repo_path).resolve()
    if not repo_path.exists():
        print(f"Error: Repository path does not exist: {repo_path}")
        return 1

    # Check if resolved path is still a directory (prevents symlink issues)
    if not repo_path.is_dir():
        print(f"Error: Repository path is not a directory: {repo_path}")
        return 1

    if not (repo_path / ".git").exists():
        print(f"Error: Not a git repository: {repo_path}")
        return 1

    # Initialize database
    try:
        db = Database(connection_string=args.db_connection)
        if args.verbose:
            print("Connected to database")
    except Exception as e:
        print(f"Error connecting to database: {e}")
        return 1

    # Initialize collector and inserter
    try:
        collector = GitCollector(str(repo_path))
        inserter = DatabaseInserter(db)
    except Exception as e:
        print(f"Error initializing collector: {e}")
        return 1

    # Collect repository information
    if args.verbose:
        print("Collecting repository information...")
    try:
        repo_info = collector.get_repository_info()
        if args.commercial_name:
            repo_info["commercial_name"] = args.commercial_name
        if args.description:
            repo_info["description"] = args.description
    except Exception as e:
        print(f"Error collecting repository info: {e}")
        return 1

    # Insert repository
    if args.verbose:
        print(f"Inserting repository: {repo_info['name']}")
    try:
        repo_id = inserter.insert_repository(repo_info)
        if args.verbose:
            print(f"Repository ID: {repo_id}")
    except Exception as e:
        print(f"Error inserting repository: {e}")
        return 1

    # Collect commits
    if args.verbose:
        print("Collecting commits...")
    try:
        commits = collector.get_all_commits()
        if args.verbose:
            print(f"Found {len(commits)} commits")
    except Exception as e:
        print(f"Error collecting commits: {e}")
        return 1

    # Insert commits
    if args.verbose:
        print("Inserting commits...")
    try:
        inserter.insert_commits(repo_id, commits)
        if args.verbose:
            print(f"Inserted {len(commits)} commits")
    except Exception as e:
        print(f"Error inserting commits: {e}")
        return 1

    # Collect branches
    if args.verbose:
        print("Collecting branches...")
    try:
        branches = collector.get_all_branches()
        if args.verbose:
            print(f"Found {len(branches)} branches")
    except Exception as e:
        print(f"Error collecting branches: {e}")
        return 1

    # Insert branches
    if args.verbose:
        print("Inserting branches...")
    try:
        branch_ids = inserter.insert_branches(repo_id, branches, commits)
        if args.verbose:
            print(f"Inserted {len(branch_ids)} branches")
    except Exception as e:
        print(f"Error inserting branches: {e}")
        return 1

    # Collect tags
    if args.verbose:
        print("Collecting tags...")
    try:
        tags = collector.get_all_tags()
        if args.verbose:
            print(f"Found {len(tags)} tags")
    except Exception as e:
        print(f"Error collecting tags: {e}")
        return 1

    # Insert tags
    if args.verbose:
        print("Inserting tags...")
    try:
        inserter.insert_tags(repo_id, tags, branch_ids)
        if args.verbose:
            print(f"Inserted {len(tags)} tags")
    except Exception as e:
        print(f"Error inserting tags: {e}")
        return 1

    # Insert merge information
    if args.verbose:
        print("Inserting merge information...")
    try:
        inserter.insert_merge_info(repo_id, commits, branch_ids)
        if args.verbose:
            print("Merge information inserted")
    except Exception as e:
        print(f"Error inserting merge information: {e}")
        return 1

    # Calculate statistics
    if not args.skip_statistics:
        if args.verbose:
            print("Calculating statistics...")
        try:
            inserter.calculate_statistics(repo_id)
            if args.verbose:
                print("Statistics calculated")
        except Exception as e:
            print(f"Error calculating statistics: {e}")
            return 1

    if args.verbose:
        print("Done!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
