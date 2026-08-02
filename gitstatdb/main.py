"""Main entry point for gitstatdb."""
import argparse
import os
import sys
import time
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
        nargs="?",
        help="Path to git repository (optional only with --recalculate-statistics)"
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
        "--recalculate-statistics",
        action="store_true",
        help="Force recalculation of all statistics (repository, branches, authors)"
    )

    parser.add_argument(
        "--recalculate-repo-stats",
        action="store_true",
        help="Force recalculation of repository statistics only"
    )

    parser.add_argument(
        "--recalculate-branch-stats",
        metavar="BRANCH_NAME",
        help="Force recalculation of statistics for a specific branch"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )

    parser.add_argument(
        "--skip-merges",
        action="store_true",
        help="Skip processing merge information (faster for repositories with many merges)"
    )

    parser.add_argument(
        "--update-merges",
        action="store_true",
        help="Only process merge information (useful for incremental updates)"
    )

    parser.add_argument(
        "--calculate-rework",
        action="store_true",
        help="Calculate rework rate for the repository"
    )

    parser.add_argument(
        "--rework-window",
        type=int,
        default=30,
        help="Lookback window in days to search for deleted code (default: 30)"
    )

    parser.add_argument(
        "--rework-age",
        type=int,
        default=30,
        help="Age threshold in days for deleted code to count as rework (default: 30)"
    )

    parser.add_argument(
        "--anonymize",
        action="store_true",
        help="Anonymize/Pseudonymize names, emails, branch names, and commit messages"
    )

    args = parser.parse_args()

    # Print EU AI Act Conformity & CE Marking declaration
    eu_registry_id = os.getenv("EU_HIGH_RISK_REGISTRY_ID", "EU-HR-2026-0004279")
    print("┌────────────────────────────────────────────────────────┐")
    print("│                  CE Conformity Mark                    │")
    print(f"│ EU High-Risk AI Registry ID: {eu_registry_id:<26} │")
    print("│                                                        │")
    print("│ WARNING: This tool is subject to the EU AI Act (Annex  │")
    print("│ III) when run in worker evaluation contexts.           │")
    print("└────────────────────────────────────────────────────────┘")


    # Handle statistics-only operations and rework calculation
    if args.recalculate_statistics or args.recalculate_repo_stats or args.recalculate_branch_stats or args.calculate_rework:
        # For --recalculate-repo-stats, --recalculate-branch-stats, and --calculate-rework, repo_path is required
        if (args.recalculate_repo_stats or args.recalculate_branch_stats or args.calculate_rework) and not args.repo_path:
            parser.error("repo_path is required when using --recalculate-repo-stats, --recalculate-branch-stats, or --calculate-rework")

        # For --recalculate-statistics, repo_path is optional (uses current directory if not provided)
        if not args.repo_path:
            # Only allowed for --recalculate-statistics
            if not args.recalculate_statistics:
                parser.error("repo_path is required")
            repo_path = Path(os.getcwd())
        else:
            repo_path = Path(args.repo_path).resolve()

        if not repo_path.exists():
            print(f"Error: Repository path does not exist: {repo_path}")
            return 1

        # Initialize database
        try:
            db = Database(connection_string=args.db_connection)
            if args.verbose:
                print("Connected to database")
        except Exception as e:
            print(f"Error connecting to database: {e}")
            return 1

        # Get repository ID
        repo_name = os.path.basename(str(repo_path).rstrip("/"))
        repo_result = db.execute_one("SELECT id FROM repository WHERE name = %s", (repo_name,))
        if not repo_result:
            print(f"Error: Repository '{repo_name}' not found in database")
            print("Please import the repository first using: gitstatdb <repo_path>")
            return 1
        repo_id = repo_result[0]

        # Get anonymization salt if anonymize is enabled
        salt = None
        if args.anonymize:
            from gitstatdb.anonymizer import get_anonymization_salt
            salt = get_anonymization_salt(str(repo_path))

        inserter = DatabaseInserter(db, anonymize=args.anonymize, anonymize_salt=salt)

        # Handle different statistics recalculation options
        # Try to get repo_path if available (for git-based file counting)
        repo_path_for_stats = None
        if repo_path:
            repo_path_for_stats = str(repo_path)

        if args.recalculate_statistics:
            if args.verbose:
                print("Recalculating all statistics...")
            inserter.calculate_statistics(repo_id, repo_path_for_stats)
            if args.verbose:
                print("All statistics recalculated")
        elif args.recalculate_repo_stats:
            if args.verbose:
                print("Recalculating repository statistics...")
            inserter.calculate_repository_statistics(repo_id, repo_path_for_stats)
            if args.verbose:
                print("Repository statistics recalculated")
        elif args.recalculate_branch_stats:
            # Find branch ID
            branch_result = db.execute_one(
                "SELECT id FROM branch WHERE repository_id = %s AND name = %s",
                (repo_id, args.recalculate_branch_stats)
            )
            if not branch_result:
                print(f"Error: Branch '{args.recalculate_branch_stats}' not found in repository '{repo_name}'")
                return 1
            branch_id = branch_result[0]
            if args.verbose:
                print(f"Recalculating statistics for branch '{args.recalculate_branch_stats}'...")
            inserter.calculate_branch_statistics(branch_id)
            if args.verbose:
                print(f"Branch statistics recalculated")
        elif args.calculate_rework:
            if args.verbose:
                print(f"Calculating rework rate (window: {args.rework_window} days, age: {args.rework_age} days)...")
            total, young, rate = inserter.calculate_rework(repo_id, str(repo_path), args.rework_window, args.rework_age)
            print(f"Rework rate calculation complete: deleted lines: {total} | young (<{args.rework_age}d): {young} | rework rate: {rate:.1%}")

        return 0

    # Normal import mode - validate repository path
    if not args.repo_path:
        parser.error("repo_path is required for import mode")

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
        # Get anonymization salt if anonymize is enabled
        salt = None
        if args.anonymize:
            from gitstatdb.anonymizer import get_anonymization_salt
            salt = get_anonymization_salt(str(repo_path))
        inserter = DatabaseInserter(db, anonymize=args.anonymize, anonymize_salt=salt)
    except Exception as e:
        print(f"Error initializing collector: {e}")
        return 1

    # Collect repository information
    if args.verbose:
        print("Collecting repository information...")
    repo_start_time = time.time()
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

    if args.verbose:
        repo_elapsed = time.time() - repo_start_time
        minutes = int(repo_elapsed // 60)
        seconds = int(repo_elapsed % 60)
        print(f"Repository processing completed in {minutes}m {seconds}s")

    # Check if repository already exists and get last commit date for incremental updates
    last_commit_date = None
    try:
        last_commit_date = db.get_last_commit_date(repo_id)
        if last_commit_date and args.verbose:
            print(f"Incremental mode: Last commit date was {last_commit_date}")
    except Exception as e:
        if args.verbose:
            print(f"Could not determine last commit date: {e}")

    # Handle --update-merges mode: only process merges, skip everything else
    if args.update_merges:
        if args.verbose:
            print("Update merges mode: collecting commits and branches for merge processing...")

        # Collect commits (need all commits to find merge commits)
        commits_start_time = time.time()
        try:
            commits = collector.get_all_commits()
            if args.verbose:
                print(f"Found {len(commits)} commits")
        except Exception as e:
            print(f"Error collecting commits: {e}")
            return 1

        # Get branch IDs from database
        try:
            branch_results = db.execute(
                "SELECT id, name FROM branch WHERE repository_id = %s",
                (repo_id,)
            )
            branch_ids = {name: bid for bid, name in branch_results}
            if args.verbose:
                print(f"Found {len(branch_ids)} branches in database")
        except Exception as e:
            print(f"Error fetching branches: {e}")
            return 1

        if args.verbose:
            commits_elapsed = time.time() - commits_start_time
            minutes = int(commits_elapsed // 60)
            seconds = int(commits_elapsed % 60)
            print(f"Data collection completed in {minutes}m {seconds}s")
    else:
        # Normal mode: collect and insert everything
        # Collect commits (incremental if repository exists)
        if args.verbose:
            if last_commit_date:
                print(f"Collecting new commits since {last_commit_date}...")
            else:
                print("Collecting all commits...")
        commits_start_time = time.time()
        try:
            commits = collector.get_all_commits(since_date=last_commit_date)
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

        if args.verbose:
            commits_elapsed = time.time() - commits_start_time
            minutes = int(commits_elapsed // 60)
            seconds = int(commits_elapsed % 60)
            print(f"Commits processing completed in {minutes}m {seconds}s")

        # Collect branches
        if args.verbose:
            print("Collecting branches...")
        branches_start_time = time.time()
        try:
            branches = collector.get_all_branches()
            if args.verbose:
                print(f"Found {len(branches)} branches")
        except Exception as e:
            print(f"Error collecting branches: {e}")
            return 1

        # Insert branches (mark deleted if incremental mode)
        if args.verbose:
            print("Inserting branches...")
        try:
            mark_deleted = last_commit_date is not None  # Only mark deleted in incremental mode
            branch_ids = inserter.insert_branches(repo_id, branches, commits, mark_deleted=mark_deleted, collector=collector)
            if args.verbose:
                print(f"Processed {len(branch_ids)} branches")
                if mark_deleted:
                    print("(Deleted branches will be marked if any)")
        except Exception as e:
            print(f"Error inserting branches: {e}")
            return 1

        if args.verbose:
            branches_elapsed = time.time() - branches_start_time
            minutes = int(branches_elapsed // 60)
            seconds = int(branches_elapsed % 60)
            print(f"Branches processing completed in {minutes}m {seconds}s")

        # Collect tags
        if args.verbose:
            print("Collecting tags...")
        tags_start_time = time.time()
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

        if args.verbose:
            tags_elapsed = time.time() - tags_start_time
            minutes = int(tags_elapsed // 60)
            seconds = int(tags_elapsed % 60)
            print(f"Tags processing completed in {minutes}m {seconds}s")

    # Insert merge information (skip if --skip-merges is set)
    if not args.skip_merges:
        if args.verbose:
            print("Inserting merge information...")
        merges_start_time = time.time()
        try:
            inserter.insert_merge_info(repo_id, commits, branch_ids)
            if args.verbose:
                print("Merge information inserted")
        except Exception as e:
            print(f"Error inserting merge information: {e}")
            return 1

        if args.verbose:
            merges_elapsed = time.time() - merges_start_time
            minutes = int(merges_elapsed // 60)
            seconds = int(merges_elapsed % 60)
            print(f"Merges processing completed in {minutes}m {seconds}s")
    elif args.verbose:
        print("Skipping merge information (--skip-merges)")

    # Calculate statistics (only if there were new commits or in full mode)
    if not args.skip_statistics:
        if args.verbose:
            if last_commit_date and len(commits) == 0:
                print("No new commits, skipping statistics recalculation")
            else:
                print("Calculating statistics...")
        stats_start_time = time.time()
        try:
            if not last_commit_date or len(commits) > 0:
                inserter.calculate_statistics(repo_id, str(repo_path))
                if args.verbose:
                    print("Statistics calculated")
        except Exception as e:
            print(f"Error calculating statistics: {e}")
            return 1

        if args.verbose and (not last_commit_date or len(commits) > 0):
            stats_elapsed = time.time() - stats_start_time
            minutes = int(stats_elapsed // 60)
            seconds = int(stats_elapsed % 60)
            print(f"Statistics calculation completed in {minutes}m {seconds}s")

    inserter.do_denormalizations(repo_id)

    if args.verbose:
        total_elapsed = time.time() - repo_start_time
        minutes = int(total_elapsed // 60)
        seconds = int(total_elapsed % 60)
        print(f"ETL process done in {minutes}m {seconds}s")

    return 0


if __name__ == "__main__":
    sys.exit(main())
