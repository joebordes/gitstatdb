# GitStatDB External Reporting Tools

This directory contains resources to connect **GitStatDB** with external reporting and Business Intelligence tools.

> **⚠️ COMMERCIAL / ON-DEMAND FEATURES**
>
> The advanced reporting templates, dashboard configurations, and setup scripts available in this directory are provided as **On-Demand Services**.
>
> While the core GitStatDB database extractor is open source, the pre-configured dashboards for Metabase, Superset, and other tools are premium features. **If you are interested in accessing these reporting suites, please contact the author to arrange payment and delivery.**

---

## Entity Relation Diagram

Is located at [sql/EntityRelationDiagram.pdf](sql/EntityRelationDiagram.pdf)

## Statistical Concepts

### Churn

In the world of software engineering and code auditing, calculating churn depends on **what you are trying to measure**.

For a ranking of "effort" or "activity," the most standard metric is the **sum of all changes**.

#### 1. The Most Common Metric: Total Churn (sum of all changes)

This is called **Code Churn**. It treats every manual action (writing a new line or removing an old/buggy one) as work performed.

* **Why use it:** It represents the total amount of "touch" an author has had on the codebase.
* **Ranking logic:** An author with 200 changes is considered more active than one with 50 changes.

#### 2. The Net Growth Metric (difference of all changes)

This is the **Net Change**. It tells you how much the codebase actually grew in size.

* **Why use it:** It’s useful for tracking project bloat.
* **Ranking logic:** A high number means the author adds lots of features; a **negative** number is actually often highly valued in senior engineers because it means they are **refactoring** and simplifying the code (removing more than they add).

#### 3. The "Impact" Metric (The "Max" approach)

Some auditors prefer to look only at **Insertions**.

* **Why use it:** Deletions are often the result of automated tools or deleting entire blocks, which takes less "brain power" than writing new logic.

#### Definition of Churn in GitStatDB

GitStatDB uses the Total Churn measure as it shows how frequently a file or section of code is modified within a short period. We extract this from the `file_change` table by analyzing how many times a `file_id` appears linked to different `commit_id` values.

It helps us:

- Identifying Hotspots: Files with high churn rates are often "hotspots" where technical debt or unnecessary complexity accumulates.
- Risk of Errors: Statistically, a constantly changing file has a higher probability of introducing bugs or regressions than a stable file.

#### How to generate this ranking via Command Line

If you want Git to do the math for you and rank the authors based on **Churn (Additions + Deletions)** between those two points, run this:

```bash
git shortstat 1c4c967c34596b5e35a45f3006b14d5bc51a4b12..HEAD --format='%aN' | awk '
  /^ / {add+=$4; subs+=$6} 
  /^[^ ]/ {author=$0} 
  END {print author " Total Churn: " add+subs}'
```

**and you can understand why we need GitStatDB**

## Metabase

Once you have acquired the premium Metabase pack, follow these instructions to visualize your Git statistics:

1.  **Prepare the Database**:
    *   Create a new MySQL database for Metabase data.
    *   Load the provided dump file into it:
        ```bash
        mysql -u root -p new_metabase_db < reporting/metabase/gitstatsmb.sql
        ```

2.  **Configure Access**:
    *   Create a non-root MySQL user specifically to run Metabase and access the database.

3.  **Update Connection Details**:
    *   You must update the connection settings to point to your specific `gitstatdb` data.
    *   Edit the Metabase database directly (using tools like phpMyAdmin or Adminer).
    *   Locate the **`metabase_database`** table.
    *   Find the row labeled **"GIT Statistics"**.
    *   Update the `details` column (or host/user/password fields) to match the credentials `gitstatdb` uses to connect to your repository data.

4.  **Install and Run**:
    *   Download the Metabase `.jar` file and place it into the `reporting/metabase/` directory.
    *   Edit the `runmb.sh` script to adapt environment variables to your system if necessary.
    *   Start Metabase:
        ```bash
        ./runmb.sh
        ```

## Superset

*Status: Experimental / On-Demand*

Work on Superset integration is available upon request. Most of the complex SQL logic (such as author aggregation and churn stats) is already handled at the database level, making migration from Metabase to Superset straightforward if required.

## Custom Reports & Others

If you require integration with other BI tools (Tableau, PowerBI, Grafana) or need specific custom SQL reports (e.g., "Authors of the Month" or specific churn metrics), these services are available on an on-demand basis.

**Contact the author for a quote.**