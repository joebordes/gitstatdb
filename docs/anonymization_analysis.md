# GitStatsDB Anonymization Analysis

**Date:** August 2, 2026  
**Subject:** Proposal and design for data anonymization/pseudonymization to meet EU AI Act requirements and support NAO reporting.

---

## 1. Feasibility Analysis

### Approach A: Absolute Anonymity
*   **Goal:** Prevent re-identification even if an observer has access to both the database and the raw Git repository history.
*   **Feasibility:** Impractical. Git data is structurally rich. Because timestamps, lines added/deleted, and commit relationship graph topology act as highly unique "quasi-identifiers", any database entry can be matched back to a raw git commit with high probability.
*   **Impact:** Achieving absolute anonymity would require high-level aggregation (e.g., weekly totals) before database insertion, completely eliminating the utility of granular developer metrics like Cycle Time, Review Time, or Rework.

### Approach B: Pseudonymization (Data Masking) — *RECOMMENDED & IMPLEMENTED*
*   **Goal:** Replace direct identifiers (names, emails, branch names, commit messages) with salted hashes or sequential pseudonyms, protecting individual identities in the database while retaining high-precision metrics.
*   **Feasibility:** Highly practical.
*   **Impact:** Under this approach, the database schema remains unchanged. Developer metrics (Cycle Time, Review Time, etc.) can be calculated exactly, but the database itself does not contain plain-text names or emails.

---

## 2. Implementation Specifications for Option `--anonymize`

When `--anonymize` is enabled:
1.  **Salt Generation:** A unique 16-byte hex salt is fetched from the environment (`GITSTATDB_SALT`) or stored persistently in the repository's `.git/gitstatdb_salt` file. If writing fails, it falls back to a deterministic hash of the repository name to ensure consistency.
2.  **Authors:**
    *   `name`: Transformed into a unique pseudonym (e.g., `dev_c3f81e8b`).
    *   `email`: Transformed into a salted SHA-256 hash (e.g., `a7d8c8b...f9a@anonymized.local`).
3.  **Commits:**
    *   `hash` and `parent_hashes`: Hashed using the salted SHA-256 to break direct search correlation.
    *   `message`: Masked to `"Commit message anonymized"`.
4.  **Branches:**
    *   Protected branches (`main`, `master`, `develop`, `trunk`, and the repository's default branch) are preserved to keep ETL and statistics logic functioning correctly.
    *   All other branches are anonymized to `branch_` + first 8 characters of their salted hash.
5.  **Tags:**
    *   Version-like tags (e.g., matching `v?(\d+\.)*\d+`) are preserved.
    *   Other tags are hashed to `tag_` + first 8 characters of their salted hash.
    *   Tagger names and emails are pseudonymized.
    *   Messages are masked to `"Tag message anonymized"`.

### Rationale for Anonymizing Branches and Tag Messages

*   **Branch Names as Quasi-Identifiers:** In team development workflows, branch naming conventions often explicitly reference the developer (e.g., `feature/john-login`) or include ticketing/issue IDs (e.g., `jira-4012-fix`). An observer could easily map these plain-text strings to external databases or issue trackers to reconstruct the developer's identity. Non-protected branches must be obfuscated to prevent this correlation.
*   **Tag Messages as Free-form Text Risk:** Like commit messages, annotated tag messages are free-form text blocks where developers might inadvertently enter direct names, deployment authorizations, or other PII (e.g., `"v1.0.0 built by Jane Doe"`). Masking tag messages eliminates the risk of accidental PII leakage in the database.

---

## 3. Performance Impact
*   **Write/ETL Overhead:** Negligible ($<1\%$). Python's built-in `hashlib` handles SHA-256 generation in microseconds per record.
*   **Read/Query Overhead:** 0% difference. The database structure (tables, foreign keys, indexes) is unchanged.
