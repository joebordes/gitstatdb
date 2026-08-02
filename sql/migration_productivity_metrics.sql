-- Migration script to add productivity metrics support to gitstatdb

-- 1. Add is_revert column to commit table
ALTER TABLE commit ADD COLUMN is_revert BOOLEAN DEFAULT FALSE;
CREATE INDEX idx_commit_is_revert ON commit(is_revert);

-- 2. Add cycle_time_seconds and review_time_seconds to branch_statistics
ALTER TABLE branch_statistics ADD COLUMN cycle_time_seconds INT DEFAULT NULL;
ALTER TABLE branch_statistics ADD COLUMN review_time_seconds INT DEFAULT NULL;

-- 3. Create rework_statistics table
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
