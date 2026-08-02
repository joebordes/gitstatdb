<table border=0 style="border: none;">
  <tr>
    <td align="left" valign="top">
      <h3>GitStatDB Project</h3>
      <p>This tool analyzes Git repositories and stores the statistics in a database for visualization via reporting tools like Metabase. It tracks file changes, commit history, and developer activity across branches.</p>
    </td>
    <td align="center" valign="middle">
      <img src="https://raw.githubusercontent.com/joebordes/gitstatdb/refs/heads/main/images/logo.png" width="250" alt="GitStatDB Logo">
    </td>
  </tr>
</table>

## Overview

gitstatdb extracts comprehensive statistics from git repositories and stores them in a MySQL database. Ready to connect Metabase, Superset, or any other of the many amazing reporting tools out there. So, an **ETL process for your git repository**.

It captures:

- **Repositories**: Name, commercial name, description, remote origin, default branch, creation date and author (from first commit)
- **Branches**: All branches (even deleted ones) with commit counts, churn, creation dates, and deletion dates
- **Commits**: Full commit history with authors and committers, messages, file changes, churn, parent commit hashes, and merge status
- **Authors**: Normalized author information (tracks both commit authors and committers separately)
- **Files**: All files tracked in the repository with file extensions
- **File Changes**: Detailed per-commit file changes (added, modified, deleted, renamed, copied) with line-level statistics
- **Tags**: Git tags (both annotated and lightweight) with metadata, author, and messages
- **Merges**: Merge relationships between branches with automatic detection of source and target branches
- **Statistics**: Pre-calculated statistics for repositories, branches, and authors

## Installation

1. Install the package and dependencies:
```bash
# Install in editable mode (recommended for development)
pip install -e .

# Or install dependencies separately, then the package
pip install -r requirements.txt
pip install -e .
```

2. Set up MySQL database:
```bash
# Create database
mysql -u root -p -e "CREATE DATABASE gitstatdb;"

# Run schema
mysql -u root -p gitstatdb < sql/schema.sql
```

3. Configure database connection:
```bash
# Copy the example .env file
cp .env.example .env

# Edit .env with your database credentials
nano .env  # or use your preferred editor
```

## Configuration

Database credentials can be configured in two ways:

### Option 1: Using .env file (Recommended)

Create a `.env` file in the project root (copy from `.env.example`):

```bash
DB_HOST=localhost
DB_PORT=3306
DB_NAME=gitstatdb
DB_USER=your_username
DB_PASSWORD=your_password
```

The `.env` file is automatically loaded when the application starts.

### Option 2: Environment variables

Alternatively, set environment variables directly:

```bash
export DB_HOST=localhost
export DB_PORT=3306
export DB_NAME=gitstatdb
export DB_USER=your_username
export DB_PASSWORD=your_password
```

**Note:** The `.env` file takes precedence if both are set. Make sure to add `.env` to your `.gitignore` to avoid committing credentials.

## Usage

### Running the Tool

You can run gitstatdb in three ways:

1. **Using the installed command** (recommended):
   ```bash
   gitstatdb /path/to/repository
   ```

2. **As a Python module**:
   ```bash
   python -m gitstatdb.main /path/to/repository
   ```

3. **Directly executing main.py**:
   ```bash
   python gitstatdb/main.py /path/to/repository
   ```

### Basic Usage

Import a git repository into the database:

```bash
gitstatdb /path/to/repository
```

### With Options

```bash
gitstatdb /path/to/repository \
    --commercial-name "My Project" \
    --description "Project description" \
    --skip-merges \
    --verbose
```

### Incremental Updates

gitstatdb supports incremental updates. When you run it on a repository that has already been processed:

- **New commits**: Only commits newer than the last processed commit are collected and inserted
- **New branches**: New branches are added automatically
- **Deleted branches**: Branches are marked as deleted using two methods:
  1. Branches that exist in the database but are no longer found in the repository
  2. Local branches whose remote tracking branches have been deleted (detected via `git branch -vv | grep ": gone]"`)
- **Statistics**: Statistics are automatically recalculated only if new commits were found (skipped if no new commits)

**Note:** Deleted branches are only detected and marked in incremental mode: they will **NOT** be marked in the initial execution.

### Initial Execution Expectations

The first execution is, by far, the most complex and time-consuming. To give you some orientation, I share here two executions

<table border=0 style="border: none;">
  <tr>
    <td align="left" valign="top">
    <p><pre>
Connected to database
Collecting repository information...
Inserting repository: enterticket-src
Repository ID: 1
Repository processing completed in 0m 0s
Collecting all commits...
Found 24896 commits
Inserting commits...
Inserted 24896 commits
Commits processing completed in 12m 24s
Collecting branches...
Found 4562 branches
Inserting branches...
Processed 4559 branches
Branches processing completed in 77m 14s
Collecting tags...
Found 1 tags
Inserting tags...
Inserted 1 tags
Tags processing completed in 0m 0s
Inserting merge information...
Merge information inserted
Merges processing completed in 0m 23s
Calculating statistics...
Statistics calculated
Statistics calculation completed in 21m 5s
ETL process done in 111m 7s

real	111m8,771s
user	12m27,157s
sys	4m9,540s
</pre></p>
    </td>
    <td align="left" valign="top">
    <p><pre>
Connected to database
Collecting repository information...
Inserting repository: coreBOSNG
Repository ID: 1
Repository processing completed in 0m 0s
Collecting all commits...
Found 21465 commits
Inserting commits...
Inserted 21465 commits
Commits processing completed in 7m 2s
Collecting branches...
Found 376 branches
Inserting branches...
Processed 376 branches
Branches processing completed in 3m 3s
Collecting tags...
Found 3 tags
Inserting tags...
Inserted 3 tags
Tags processing completed in 0m 0s
Inserting merge information...
Merge information inserted
Merges processing completed in 0m 2s
Calculating statistics...
Statistics calculated
Statistics calculation completed in 1m 35s
ETL process done in 11m 53s

real	11m44,072s
user	4m26,325s
sys	2m50,068s
</pre></p>
    </td>
  </tr>
</table>

As you can see, there is an enormous difference. While the number of commits is similar, 24896 versus 21465, what marks the difference is the branches. This is logical when you look at the database structure. We save the relation of commits per branch in the `commits_branch` table, so we know which commits are in each branch. The thing is that when you create a branch, all the commits in the parent branch are shared, and when you merge that branch back into the parent, the new commits are also shared between the two branches. In the above two examples, the project with 376 branches has a commit_branch table with 6 million rows, and the project with  4562 branches has 56 million rows in that table. That takes a while to insert :-)

Once you get this first execution, keeping the statistics up to date is much faster. I recommend you execute once a day or once a week, depending on the activity of your project.

### Performance Tips

As an orientation, a repository with 24887 commits and 4558 branches (5 years), produces a commit_merge table with 60 million rows and 8000 merges. That takes about 2 hours for the first launch. Then all future launches are incremental and much faster.

For large repositories with many merges, use `--skip-merges` to significantly speed up the import process if merge information is not needed.

The tool uses batch processing for optimal performance (batch size: 4000 records) and automatically skips statistics recalculation when no new commits are found in incremental mode.

Although the database structure is ready to hold many repositories, due to the high volume of records in the commit and merge tables, I recommend creating a separate database for each repository. This also makes reporting easier as you don't have to add the repository name or id condition in all your SQL WHERE conditions.

### Recalculating Statistics

Force recalculation of statistics without re-importing the repository:

```bash
# Recalculate all statistics (repository, branches, authors)
gitstatdb /path/to/repository --recalculate-statistics

# Recalculate only repository-level statistics
gitstatdb /path/to/repository --recalculate-repo-stats

# Recalculate statistics for a specific branch
gitstatdb /path/to/repository --recalculate-branch-stats main
```

### Merge Processing Options

Control merge information processing:

```bash
# Skip merge processing entirely (faster for repositories with many merges)
gitstatdb /path/to/repository --skip-merges

# Only process merge information (useful for incremental updates)
# This assumes commits and branches are already in the database
gitstatdb /path/to/repository --update-merges
```

**Note:** The `--update-merges` option is useful when you've already imported commits and branches, but want to update or recalculate merge relationships without re-processing everything.

### Rework Calculation Options

Calculate rework rate (share of deleted lines under N days old when deleted) for the repository:

```bash
# Calculate rework with default options (window: 30 days, age: 30 days)
gitstatdb /path/to/repository --calculate-rework

# Customize window and age limits
gitstatdb /path/to/repository --calculate-rework --rework-window 14 --rework-age 14
```

### Command Line Options

- `repo_path`: Path to git repository (optional when using `--recalculate-statistics`, required for other `--recalculate-*` options and `--calculate-rework`)
- `--db-connection`: MySQL connection string (not used, kept for compatibility. Use DB_NAME, DB_USER, DB_PASSWORD env vars)
- `--commercial-name`: Commercial name for the repository
- `--description`: Description of the repository
- `--skip-statistics`: Skip calculating statistics tables during import
- `--recalculate-statistics`: Force recalculation of all statistics (repository, branches, authors). Can be run without `repo_path` if the repository already exists in the database
- `--recalculate-repo-stats`: Force recalculation of repository statistics only (requires `repo_path`)
- `--recalculate-branch-stats BRANCH_NAME`: Force recalculation of statistics for a specific branch (requires `repo_path`)
- `--skip-merges`: Skip processing merge information (faster for repositories with many merges)
- `--update-merges`: Only process merge information (useful for incremental updates; assumes commits and branches are already in the database)
- `--calculate-rework`: Calculate rework rate for the repository (requires `repo_path`)
- `--rework-window WINDOW`: Lookback window in days to search for deleted code (default: 30)
- `--rework-age AGE`: Age threshold in days for deleted code to count as rework (default: 30)
- `--verbose`, `-v`: Verbose output with timing information for each processing stage

## Database Schema

The database schema includes:

- `author`: Normalized author information (tracks both commit authors and committers)
- `repository`: Repository metadata including commercial name, description, remote origin, default branch, and creation date/author (set from first commit)
- `branch`: Branch information with statistics, creation date, deletion status, and deletion date
- `commit`: Commit details with author, committer, churn metrics, parent commit hashes (JSON), merge status, and `is_revert` status
- `commit_branch`: Many-to-many relationship between commits and branches
- `file`: Files tracked in the repository with file extensions and path hashing for efficient lookups
- `file_change`: Individual file changes per commit (added, modified, deleted, renamed, copied) with line-level statistics
- `tag`: Git tags (both annotated and lightweight) with author, message, and date
- `merge`: Merge relationships with automatic detection of source and target branches
- `repository_statistics`: Aggregated repository statistics
- `branch_statistics`: Aggregated branch statistics (now including pre-calculated cycle and review times)
- `author_repository_statistics`: Author contribution statistics per repository
- `rework_statistics`: Cached rework metrics (total deleted lines, young deleted lines, rework rate) per repository.

See `sql/schema.sql` and `sql/EntityRelationDiagram.pdf` for the complete schema definition.

## Example Queries

### Top contributors by commits
```sql
SELECT a.name, a.email, ars.total_commits, ars.total_churn
FROM author_repository_statistics ars
JOIN author a ON a.id = ars.author_id
JOIN repository r ON r.id = ars.repository_id
WHERE r.name = 'my-repo'
ORDER BY ars.total_commits DESC
LIMIT 10;
```

### Branch statistics
```sql
SELECT b.name, bs.total_commits, bs.total_churn,
       bs.first_commit_date, bs.last_commit_date
FROM branch_statistics bs
JOIN branch b ON b.id = bs.branch_id
JOIN repository r ON r.id = b.repository_id
WHERE r.name = 'my-repo'
ORDER BY bs.total_commits DESC;
```

### Commits by month
```sql
SELECT DATE_TRUNC('month', commit_date) as month, COUNT(*) as commits
FROM commit c
JOIN commit_branch cb ON cb.commit_id = c.id
JOIN branch b ON b.id = cb.branch_id
JOIN repository r ON r.id = b.repository_id
WHERE r.name = 'my-repo'
GROUP BY month
ORDER BY month;
```
## External Reporting

[See External Reporting README](reporting/README.md)

## Development

The codebase is organized as follows:

- `gitstatdb/db.py`: Database connection and utility functions
- `gitstatdb/git_collector.py`: Git repository data collection
- `gitstatdb/inserter.py`: Database insertion logic
- `gitstatdb/main.py`: Main entry point and CLI

## Pending work

Besides supporting other reporting platforms, the section about the number of lines of code needs attention. It is not an easy topic, but I have a clear idea of what is needed and how to cover that requirement. Waiting for the next call for help :-)

## EU AI Act Compliance & Conformity

This system is classified as a **High-Risk AI System** under Annex III (HR/Employment & Workers Management) of the EU AI Act when integrated with downstream AI evaluation/monitoring tools (e.g., NAO).

* **EU Registry ID:** [EU-HR-2026-0004279](https://ec.europa.eu/ai-registry/EU-HR-2026-0004279)
* **CE Mark:** Declared in conformity with EU AI Act obligations.
* **Compliance Documentation:** Detailed instructions, guidelines, and risk assessments are available in the [docs/](file:///home/joe/workspace/gitstatdb/docs) directory:
  * [High-Risk Integration Design](file:///home/joe/workspace/gitstatdb/docs/high_risk_integration_design.md)
  * [EU AI Act High-Risk Analysis](file:///home/joe/workspace/gitstatdb/docs/eu_ai_act_high_risk_analysis.md)
  * [EU AI Act Risk Assessment](file:///home/joe/workspace/gitstatdb/docs/eu_ai_act_risk_assessment.md)

## License

MIT. See the LICENSE file for details, including high-risk classification declarations.

