import os
from sqlalchemy import create_engine, text
import pandas as pd
from supabase import create_client
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv()

# Connect to PostgreSQL
try:
    conn_str = os.environ.get("PSQL_KEY")
    if not conn_str:
        raise ValueError("PSQL_KEY environment variable is missing.")

    # Create SQLAlchemy engine
    engine = create_engine(conn_str)
    print("Successfully connected to PostgreSQL!")
except Exception as e:
    print(f"Error connecting to PostgreSQL: {e}")
    exit()

# Connect to Supabase
try:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")

    if not url or not key:
        raise ValueError("Supabase URL or KEY is missing.")

    supabase = create_client(url, key)
    print("Successfully connected to Supabase!")
except Exception as e:
    print(f"Error connecting to Supabase: {e}")
    exit()

# Function to sync job roles
def sync_job_roles():
    """
    Sync karmafy_jobrole table from PostgreSQL to Supabase
    """
    print("=" * 80)
    print("SYNCING JOB ROLES")
    print("=" * 80)
    print()
    
    try:
        # Fetch max updatedAt from Supabase to determine what needs syncing
        response = (
            supabase.table("karmafy_jobrole")
            .select("updatedAt")
            .not_.is_("updatedAt", None)
            .order("updatedAt", desc=True)
            .limit(1)
            .execute()
        )
        
        if not response.data:
            print("No existing job roles found in Supabase. Starting fresh sync...")
            max_updated_at_str = '1970-01-01 00:00:00'
        else:
            max_updated_at = response.data[0]["updatedAt"]
            print(f"Max updatedAt in Supabase: {max_updated_at}")
            
            # Convert to datetime
            if isinstance(max_updated_at, str):
                if 'T' in max_updated_at:
                    max_updated_at_dt = datetime.fromisoformat(max_updated_at.replace('Z', '+00:00'))
                else:
                    max_updated_at_dt = datetime.fromisoformat(max_updated_at)
            elif hasattr(max_updated_at, 'isoformat'):
                max_updated_at_dt = max_updated_at
            else:
                max_updated_at_dt = datetime.fromisoformat(str(max_updated_at))
            
            max_updated_at_str = max_updated_at_dt.strftime('%Y-%m-%d %H:%M:%S')
    
    except Exception as e:
        print(f"Error fetching max updatedAt for job roles: {e}")
        max_updated_at_str = '1970-01-01 00:00:00'
    
    # Fetch job roles from PostgreSQL
    job_roles_query = f"""
    SELECT 
        id,
        name,
        "createdAt" AS created_at,
        "updatedAt" AS updated_at,
        alternate_roles,
        keywords,
        "jobTitlesToApplyFor" AS job_titles_to_apply_for
    FROM "karmafy_jobrole"
    WHERE "updatedAt" > '{max_updated_at_str}'
    ORDER BY "updatedAt" DESC;
    """
    
    try:
        print(f"Fetching job roles updated after: {max_updated_at_str}")
        print("-" * 80)
        
        df_roles = pd.read_sql(text(job_roles_query), engine)
        print(f"Fetched {len(df_roles):,} job roles from PostgreSQL.\\n")
        
        if len(df_roles) == 0:
            print("No new job roles to sync.")
            return
        
        # Prepare job roles data for Supabase
        # NOTE: We DON'T include 'id' because Supabase auto-generates it
        roles_data = []
        for idx, row in df_roles.iterrows():
            role_data = {
                "name": row.get("name") if pd.notna(row.get("name")) else "",
                "createdAt": row.get("created_at").isoformat() if pd.notna(row.get("created_at")) else None,
                "updatedAt": row.get("updated_at").isoformat() if pd.notna(row.get("updated_at")) else None,
                "alternate_roles": row.get("alternate_roles") if pd.notna(row.get("alternate_roles")) else None,
                "keywords": row.get("keywords") if pd.notna(row.get("keywords")) else None,
                "jobTitlesToApplyFor": row.get("job_titles_to_apply_for") if pd.notna(row.get("job_titles_to_apply_for")) else None,
            }
            roles_data.append(role_data)
        
        # Replace NaN/None values
        for record in roles_data:
            for key, value in record.items():
                if pd.isna(value):
                    record[key] = None
        
        # Insert to Supabase
        print(f"Inserting {len(roles_data)} job roles to Supabase...")
        print("-" * 80)
        
        batch_size = 100  # Smaller batch for job roles
        total_inserted = 0
        total_skipped = 0
        
        for i in range(0, len(roles_data), batch_size):
            batch = roles_data[i:i + batch_size]
            if batch:
                try:
                    # Try insert - if it fails due to duplicates, that's okay
                    response = supabase.table("karmafy_jobrole").insert(batch).execute()
                    batch_inserted = len(response.data) if response.data else 0
                    total_inserted += batch_inserted
                    print(f"✓ Batch {i // batch_size + 1}: Inserted {batch_inserted}/{len(batch)} job roles")
                except Exception as batch_error:
                    error_msg = str(batch_error)
                    if "duplicate" in error_msg.lower() or "unique" in error_msg.lower():
                        total_skipped += len(batch)
                        print(f"⊘ Batch {i // batch_size + 1}: Skipped (already exists)")
                    else:
                        print(f"✗ Batch {i // batch_size + 1}: Error - {batch_error}")
        
        print()
        print(f"Job roles sync complete: {total_inserted} roles inserted, {total_skipped} skipped")
        print()
        
    except Exception as e:
        print(f"Error syncing job roles: {e}")
        import traceback
        traceback.print_exc()

# Sync job roles first
sync_job_roles()

print()
print("=" * 80)
print("SYNCING JOBS")
print("=" * 80)
print()

# Exception handling for fetching max upload date
try:
    response = (
        supabase.table("karmafy_job")
        .select("uploadDate")
        .not_.is_("uploadDate", None)
        .order("uploadDate", desc=True)
        .limit(1)
        .execute()
    )

    if not response.data:
        print("No existing data found. Starting fresh sync from beginning...")
        # Use a very old date to sync all jobs
        max_upload_date_str = '1970-01-01 00:00:00'
        end_date_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    else:
        max_upload_date = response.data[0]["uploadDate"]
        print(f"Max upload date: {max_upload_date}")
        
        # Convert max_upload_date to datetime object
        if isinstance(max_upload_date, str):
            # Handle ISO format string (with or without timezone)
            if 'T' in max_upload_date:
                max_upload_date_dt = datetime.fromisoformat(max_upload_date.replace('Z', '+00:00'))
            else:
                max_upload_date_dt = datetime.fromisoformat(max_upload_date)
        elif hasattr(max_upload_date, 'isoformat'):
            max_upload_date_dt = max_upload_date
        else:
            max_upload_date_dt = datetime.fromisoformat(str(max_upload_date))
        
        # Calculate end date (max_upload_date + 1 day)
        end_date_dt = max_upload_date_dt + timedelta(days=1)
        
        # Format dates for SQL query
        max_upload_date_str = max_upload_date_dt.strftime('%Y-%m-%d %H:%M:%S')
        end_date_str = end_date_dt.strftime('%Y-%m-%d %H:%M:%S')
    
except Exception as e:
    print(f"Error fetching max upload date: {e}")
    # Start from scratch if error occurs
    max_upload_date_str = '1970-01-01 00:00:00'
    end_date_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

# Fetch jobs from the database
sql_query = f"""
SELECT 
    id,
    source,
    title,
    company,
    location,
    url,
    description,
    "rawText" AS raw_text,
    "datePosted" AS date_posted,
    "hoursBackPosted" AS hours_back_posted,
    "yearsExpRequired" AS years_exp_required,
    "roleId" AS role_id,
    "uploadDate" AS upload_date,
    "ingestedAt" AS ingested_at,
    "scrapingStatus" AS scraping_status,
    "scrapedContentUrl" AS scraped_content_url,
    "scrapedAt" AS scraped_at,
    "lastScrapingAttempt" AS last_scraping_attempt,
    "scrapingError" AS scraping_error,
    "reservedAt" AS reserved_at,
    "reservedBy" AS reserved_by,
    "applyType" AS apply_type,
    industry_type,
    is_c2c_or_w2,
    company_logo_url,
    posted_by_profile,
    contract_type,
    company_url,
    experience_level,
    poster_full_name,
    salary,
    work_type,
    is_staffing,
    is_sponsored
FROM "karmafy_job"
WHERE "uploadDate" > '{max_upload_date_str}'
  AND "uploadDate" <= CURRENT_TIMESTAMP
ORDER BY "uploadDate" DESC;
"""

try:
    print("Fetching data from the PostgreSQL database...")
    print(f"Date range: {max_upload_date_str} to {end_date_str}")
    print("-" * 80)
    
    # Use text() to properly handle the SQL query
    df = pd.read_sql(text(sql_query), engine)
    print(f"Fetched {len(df):,} rows from PostgreSQL database.\n")
except Exception as e:
    print(f"Error fetching data from PostgreSQL: {e}")
    import traceback
    traceback.print_exc()
    exit()

if len(df) == 0:
    print("No new jobs to sync. Exiting...")
    exit()

# Process jobs
print("=" * 80)
print("PROCESSING JOBS FOR SUPABASE SYNC")
print("=" * 80)
print()

# Prepare data for Supabase insertion
jobs_data = []

for idx, row in df.iterrows():
    # Prepare data for Supabase matching the schema
    job_data = {
        "source": row.get("source") if pd.notna(row.get("source")) else "",
        "title": row.get("title") if pd.notna(row.get("title")) else "",
        "company": row.get("company") if pd.notna(row.get("company")) else "",
        "location": row.get("location") if pd.notna(row.get("location")) else "",
        "url": row.get("url") if pd.notna(row.get("url")) else "",
        "description": row.get("description") if pd.notna(row.get("description")) else "",
        "rawText": row.get("raw_text") if pd.notna(row.get("raw_text")) else "",
        "datePosted": row.get("date_posted").isoformat() if pd.notna(row.get("date_posted")) else None,
        "hoursBackPosted": int(row.get("hours_back_posted")) if pd.notna(row.get("hours_back_posted")) else 0,
        "yearsExpRequired": row.get("years_exp_required") if pd.notna(row.get("years_exp_required")) else None,
        "roleId": row.get("role_id") if pd.notna(row.get("role_id")) else None,
        "uploadDate": row.get("upload_date").isoformat() if pd.notna(row.get("upload_date")) else None,
        "ingestedAt": row.get("ingested_at").isoformat() if pd.notna(row.get("ingested_at")) else None,
        "scrapingStatus": row.get("scraping_status") if pd.notna(row.get("scraping_status")) else "",
        "scrapedContentUrl": row.get("scraped_content_url") if pd.notna(row.get("scraped_content_url")) else None,
        "scrapedAt": row.get("scraped_at").isoformat() if pd.notna(row.get("scraped_at")) and hasattr(row.get("scraped_at"), 'isoformat') else None,
        "lastScrapingAttempt": row.get("last_scraping_attempt").isoformat() if pd.notna(row.get("last_scraping_attempt")) and hasattr(row.get("last_scraping_attempt"), 'isoformat') else None,
        "scrapingError": row.get("scraping_error") if pd.notna(row.get("scraping_error")) else None,
        "reservedAt": row.get("reserved_at").isoformat() if pd.notna(row.get("reserved_at")) and hasattr(row.get("reserved_at"), 'isoformat') else None,
        "reservedBy": row.get("reserved_by") if pd.notna(row.get("reserved_by")) else None,
        "applyType": row.get("apply_type") if pd.notna(row.get("apply_type")) else None,
        "industry_type": row.get("industry_type") if pd.notna(row.get("industry_type")) else None,
        "is_c2c_or_w2": row.get("is_c2c_or_w2") if pd.notna(row.get("is_c2c_or_w2")) else None,
        "company_logo_url": row.get("company_logo_url") if pd.notna(row.get("company_logo_url")) else None,
        "posted_by_profile": row.get("posted_by_profile") if pd.notna(row.get("posted_by_profile")) else None,
        "contract_type": row.get("contract_type") if pd.notna(row.get("contract_type")) else None,
        "company_url": row.get("company_url") if pd.notna(row.get("company_url")) else None,
        "experience_level": row.get("experience_level") if pd.notna(row.get("experience_level")) else None,
        "poster_full_name": row.get("poster_full_name") if pd.notna(row.get("poster_full_name")) else None,
        "salary": row.get("salary") if pd.notna(row.get("salary")) else None,
        "work_type": row.get("work_type") if pd.notna(row.get("work_type")) else None,
        "is_staffing": row.get("is_staffing") if pd.notna(row.get("is_staffing")) else None,
        "is_sponsored": row.get("is_sponsored") if pd.notna(row.get("is_sponsored")) else None,
    }
    
    jobs_data.append(job_data)
    
    # Print progress
    if (idx + 1) % 100 == 0 or idx + 1 == len(df):
        print(f"Prepared {idx + 1}/{len(df)} jobs for sync...")

print()
print("=" * 80)
print("DATA PREPARATION COMPLETE")
print("=" * 80)
print(f"Total jobs prepared: {len(jobs_data)}")

if len(jobs_data) > 0:
    print()
    print("=" * 80)
    print("INSERTING JOBS INTO SUPABASE")
    print("=" * 80)
    
    # Replace NaN/None values with None (Supabase-friendly)
    for record in jobs_data:
        for key, value in record.items():
            if pd.isna(value):
                record[key] = None
    
    # Insert data in batches (Supabase has limits)
    table_name = "karmafy_job"
    batch_size = 100  # Reduced from 1000 to avoid timeout
    total_inserted = 0
    total_errors = 0
    
    print(f"\nInserting {len(jobs_data)} jobs into Supabase...")
    print(f"Using batch size: {batch_size}")
    print(f"This will take approximately {len(jobs_data) // batch_size} batches...")
    print("-" * 80)
    
    try:
        for i in range(0, len(jobs_data), batch_size):
            batch = jobs_data[i:i + batch_size]
            if batch:  # Ensure batch is not empty
                try:
                    response = supabase.table(table_name).insert(batch).execute()
                    batch_inserted = len(response.data) if response.data else 0
                    total_inserted += batch_inserted
                    print(f"✓ Batch {i // batch_size + 1}: Inserted {batch_inserted}/{len(batch)} rows")
                except Exception as batch_error:
                    print(f"✗ Batch {i // batch_size + 1}: Error - {batch_error}")
                    total_errors += len(batch)
        
        print()
        print(f"{'='*80}")
        print(f"SUPABASE SYNC COMPLETE")
        print(f"{'='*80}")
        print(f"Total rows inserted successfully: {total_inserted}")
        if total_errors > 0:
            print(f"Total rows with errors: {total_errors}")
        print(f"Success rate: {(total_inserted / len(jobs_data) * 100):.2f}%")
        
    except Exception as e:
        print(f"\nError inserting data to Supabase: {e}")
        print(f"Attempted to insert {len(jobs_data)} rows")
        print(f"Columns in data: {list(jobs_data[0].keys()) if jobs_data else 'N/A'}")
        import traceback
        traceback.print_exc()
else:
    print("\nNo jobs data prepared for insertion.")

print()
print("=" * 80)
print("SYNC SCRIPT COMPLETE")
print("=" * 80)
