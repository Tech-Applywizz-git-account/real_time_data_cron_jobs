# Sync Jobs Changes Summary

## Overview
Updated `sync_jobs.py` to sync data to the new `karmafy_job` table in Supabase instead of `job_jobrole_all`.

## Changes Made

### 1. Added Job Roles Sync Function
- **New Function**: `sync_job_roles()` (lines 37-150)
- Syncs the `karmafy_jobrole` table from PostgreSQL to Supabase
- Uses **upsert** to handle both inserts and updates
- Tracks last sync using `updatedAt` timestamp
- Runs before job sync to ensure referential integrity

### 2. Updated Job Sync Target Table
- **Old Table**: `job_jobrole_all`
- **New Table**: `karmafy_job`

### 3. Refactored SQL Query
- **Removed**: LEFT JOIN with `karmafy_jobrole`
- **Updated**: Fetches all fields directly from `karmafy_job` table
- **Added Fields**: All new schema fields including:
  - `scrapingStatus`, `scrapedContentUrl`, `scrapedAt`
  - `lastScrapingAttempt`, `scrapingError`
  - `reservedAt`, `reservedBy`
  - `applyType`, `industry_type`, `is_c2c_or_w2`
  - `company_logo_url`, `posted_by_profile`, `contract_type`
  - `company_url`, `experience_level`, `poster_full_name`
  - `salary`, `work_type`, `is_staffing`, `is_sponsored`

### 4. Updated Field Mappings
- **Removed Fields**:
  - `job_id`, `job_role_id`, `job_role_name` (these were from the JOIN)
  - `country` (not in new schema)

- **Updated Field Names** (to match Supabase schema):
  - `raw_text` → `rawText`
  - `date_posted` → `datePosted`
  - `hours_back_posted` → `hoursBackPosted`
  - `years_exp_required` → `yearsExpRequired`
  - `role_id` → `roleId`
  - `upload_date` → `uploadDate`
  - `ingested_at` → `ingestedAt`

### 5. Execution Flow
```
1. Connect to PostgreSQL (Karmafy)
2. Connect to Supabase
3. Sync karmafy_jobrole table (upsert)
4. Sync karmafy_job table (insert)
5. Report results
```

## Key Features

### Incremental Sync
- Only syncs records updated after last sync
- Uses `updatedAt` for job roles
- Uses `uploadDate` for jobs

### Batch Processing
- Processes in batches of 1000 records
- Avoids API rate limits
- Provides progress feedback

### Error Handling
- Comprehensive error handling for both tables
- Continues processing even if individual batches fail
- Reports success rates

### Data Validation
- Handles NULL values properly
- Converts timestamps to ISO format
- Validates data types before insertion

## Schema Compatibility

### karmafy_jobrole
✅ Fully compatible - uses upsert to sync

### karmafy_job
✅ Fully compatible with all 35+ fields
- Note: `id` is auto-generated in Supabase (not included in insert)
- All required fields are mapped correctly
- Optional fields handle NULL values properly

## Testing Recommendations

1. **Test Job Roles Sync**:
   ```bash
   # Check if job roles are syncing
   python sync_jobs.py
   ```

2. **Verify Field Mappings**:
   - Check that all fields appear correctly in Supabase
   - Verify data types match schema

3. **Monitor for Errors**:
   - Review batch processing output
   - Check for any field mapping issues

## Notes

- The `id` field in Supabase is auto-generated (identity column)
- PostgreSQL `id` from source is NOT transferred to maintain Supabase's auto-increment
- Job roles are synced first to maintain referential integrity with `roleId`
- All new fields from the schema are now included in the sync
