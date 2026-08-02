-- Git Repository Statistics Database Schema (MySQL)
-- This schema captures git repository history including branches, commits, authors, and file changes

-- Author/User table to normalize author information
CREATE TABLE author (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_author (name, email)
);

CREATE INDEX idx_author_email ON author(email);
CREATE INDEX idx_author_name ON author(name);

-- Repository table
CREATE TABLE repository (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    commercial_name VARCHAR(255),
    description TEXT,
    creation_date TIMESTAMP NULL,
    creation_author_id INT,
    remote_origin VARCHAR(512),
    default_branch VARCHAR(255),
    eu_high_risk_registry_id VARCHAR(255) DEFAULT 'EU-HR-2026-0004279',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_repo_name (name),
    FOREIGN KEY (creation_author_id) REFERENCES author(id)
);

CREATE INDEX idx_repository_name ON repository(name);
CREATE INDEX idx_repository_creation_author ON repository(creation_author_id);

-- Branch table
CREATE TABLE branch (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    repository_id INT NOT NULL,
    total_commits INT DEFAULT 0,
    churn BIGINT DEFAULT 0, -- total lines changed (added + deleted)
    author_id INT,
    creation_date TIMESTAMP NULL,
    deleted BOOLEAN DEFAULT FALSE,
    deletion_date TIMESTAMP NULL,
    is_default BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_branch (repository_id, name),
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES author(id)
);

CREATE INDEX idx_branch_repository ON branch(repository_id);
CREATE INDEX idx_branch_name ON branch(name);
CREATE INDEX idx_branch_author ON branch(author_id);
CREATE INDEX idx_branch_deleted ON branch(deleted);

-- Commit table
CREATE TABLE commit (
    id INT AUTO_INCREMENT PRIMARY KEY,
    hash VARCHAR(100) NOT NULL UNIQUE, -- SHA-1 hash (40 chars) or SHA-256 (64 chars)
    author_id INT NOT NULL,
    committer_id INT,
    message TEXT,
    creation_date TIMESTAMP NOT NULL,
    commit_date TIMESTAMP NOT NULL,
    churn BIGINT DEFAULT 0, -- lines changed in this commit
    files_changed INT DEFAULT 0,
    insertions BIGINT DEFAULT 0,
    deletions BIGINT DEFAULT 0,
    is_merge BOOLEAN DEFAULT FALSE,
    is_in_default_branch BOOLEAN NOT NULL DEFAULT FALSE,
    is_revert BOOLEAN DEFAULT FALSE,
    parent_hashes JSON, -- JSON array of parent commit hashes
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (author_id) REFERENCES author(id),
    FOREIGN KEY (committer_id) REFERENCES author(id)
);

CREATE INDEX idx_commit_hash ON commit(hash);
CREATE INDEX idx_commit_author ON commit(author_id);
CREATE INDEX idx_commit_committer ON commit(committer_id);
CREATE INDEX idx_commit_date ON commit(commit_date);
CREATE INDEX idx_is_default_branch ON commit(is_in_default_branch);
CREATE INDEX idx_commit_creation_date ON commit(creation_date);
CREATE INDEX idx_commit_is_revert ON commit(is_revert);

-- Junction table for many-to-many relationship: commits belong to branches
CREATE TABLE commit_branch (
    commit_id INT NOT NULL,
    branch_id INT NOT NULL,
    PRIMARY KEY (commit_id, branch_id),
    FOREIGN KEY (commit_id) REFERENCES commit(id) ON DELETE CASCADE,
    FOREIGN KEY (branch_id) REFERENCES branch(id) ON DELETE CASCADE
);

CREATE INDEX idx_commit_branch_commit ON commit_branch(commit_id);
CREATE INDEX idx_commit_branch_branch ON commit_branch(branch_id);

-- File table to track files in the repository
CREATE TABLE file (
    id INT AUTO_INCREMENT PRIMARY KEY,
    repository_id INT NOT NULL,
    path VARCHAR(2048) NOT NULL, -- full path relative to repository root
    path_hash VARCHAR(64) NOT NULL, -- SHA256 hash of path for unique constraint
    extension VARCHAR(20), -- file extension
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_file (repository_id, path_hash),
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE
);

CREATE INDEX idx_file_repository ON file(repository_id);
CREATE INDEX idx_file_path ON file(path(500)); -- Prefix index to avoid key length limit
CREATE INDEX idx_file_extension ON file(extension);

-- File change table to track individual file changes in commits
CREATE TABLE file_change (
    id INT AUTO_INCREMENT PRIMARY KEY,
    commit_id INT NOT NULL,
    file_id INT NOT NULL,
    change_type VARCHAR(20) NOT NULL, -- 'added', 'modified', 'deleted', 'renamed', 'copied'
    insertions BIGINT DEFAULT 0,
    deletions BIGINT DEFAULT 0,
    old_path VARCHAR(2048), -- for renamed/copied files
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (commit_id) REFERENCES commit(id) ON DELETE CASCADE,
    FOREIGN KEY (file_id) REFERENCES file(id) ON DELETE CASCADE
);

CREATE INDEX idx_file_change_commit ON file_change(commit_id);
CREATE INDEX idx_file_change_file ON file_change(file_id);
CREATE INDEX idx_file_change_type ON file_change(change_type);

-- Tag table to track git tags
CREATE TABLE tag (
    id INT AUTO_INCREMENT PRIMARY KEY,
    repository_id INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    commit_id INT NOT NULL,
    author_id INT,
    message TEXT,
    tag_date TIMESTAMP NULL,
    is_annotated BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_tag (repository_id, name),
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE,
    FOREIGN KEY (commit_id) REFERENCES commit(id),
    FOREIGN KEY (author_id) REFERENCES author(id)
);

CREATE INDEX idx_tag_repository ON tag(repository_id);
CREATE INDEX idx_tag_commit ON tag(commit_id);
CREATE INDEX idx_tag_name ON tag(name);

-- Merge table to track merge relationships
CREATE TABLE merge (
    id INT AUTO_INCREMENT PRIMARY KEY,
    merge_commit_id INT NOT NULL,
    source_branch_id INT NOT NULL,
    target_branch_id INT NOT NULL,
    merge_date TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (merge_commit_id) REFERENCES commit(id) ON DELETE CASCADE,
    FOREIGN KEY (source_branch_id) REFERENCES branch(id) ON DELETE CASCADE,
    FOREIGN KEY (target_branch_id) REFERENCES branch(id) ON DELETE CASCADE
);

CREATE INDEX idx_merge_commit ON merge(merge_commit_id);
CREATE INDEX idx_merge_source_branch ON merge(source_branch_id);
CREATE INDEX idx_merge_target_branch ON merge(target_branch_id);

-- Statistics/Summary tables for reporting
CREATE TABLE repository_statistics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    repository_id INT NOT NULL,
    total_commits INT DEFAULT 0,
    total_branches INT DEFAULT 0,
    total_tags INT DEFAULT 0,
    total_files INT DEFAULT 0,
    total_churn BIGINT DEFAULT 0,
    total_insertions BIGINT DEFAULT 0,
    total_deletions BIGINT DEFAULT 0,
    first_commit_date TIMESTAMP NULL,
    last_commit_date TIMESTAMP NULL,
    active_authors_count INT DEFAULT 0,
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_repo_stats (repository_id),
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE
);

CREATE INDEX idx_repo_stats_repository ON repository_statistics(repository_id);

-- Branch statistics for quick reporting
CREATE TABLE branch_statistics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    branch_id INT NOT NULL,
    total_commits INT DEFAULT 0,
    total_churn BIGINT DEFAULT 0,
    total_insertions BIGINT DEFAULT 0,
    total_deletions BIGINT DEFAULT 0,
    files_changed_count INT DEFAULT 0,
    first_commit_date TIMESTAMP NULL,
    last_commit_date TIMESTAMP NULL,
    cycle_time_seconds INT DEFAULT NULL,
    review_time_seconds INT DEFAULT NULL,
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_branch_stats (branch_id),
    FOREIGN KEY (branch_id) REFERENCES branch(id) ON DELETE CASCADE
);

CREATE INDEX idx_branch_stats_branch ON branch_statistics(branch_id);

-- Author statistics per repository
CREATE TABLE author_repository_statistics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    author_id INT NOT NULL,
    repository_id INT NOT NULL,
    total_commits INT DEFAULT 0,
    total_churn BIGINT DEFAULT 0,
    total_insertions BIGINT DEFAULT 0,
    total_deletions BIGINT DEFAULT 0,
    first_commit_date TIMESTAMP NULL,
    last_commit_date TIMESTAMP NULL,
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_author_repo_stats (author_id, repository_id),
    FOREIGN KEY (author_id) REFERENCES author(id) ON DELETE CASCADE,
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE
);

CREATE INDEX idx_author_repo_stats_author ON author_repository_statistics(author_id);
CREATE INDEX idx_author_repo_stats_repository ON author_repository_statistics(repository_id);

-- Indexes added while creating reports

CREATE INDEX idx_branch_is_default ON branch (is_default);

-- Rework statistics table
CREATE TABLE rework_statistics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    repository_id INT NOT NULL,
    window_days INT NOT NULL DEFAULT 30,
    age_days INT NOT NULL DEFAULT 30,
    total_deleted_lines INT NOT NULL,
    young_deleted_lines INT NOT NULL,
    rework_rate DECIMAL(5,4) NOT NULL,
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (repository_id) REFERENCES repository(id) ON DELETE CASCADE
);

CREATE INDEX idx_rework_repo ON rework_statistics(repository_id);
