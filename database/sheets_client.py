# ── sheets_client.py ─────────────────────────────────────────────────
# All Google Sheets operations live here.
# This is your permanent database — data never disappears.
#
# How it works:
# gspread is a Python library that talks to Google Sheets API.
# We authenticate using a service account (a bot Google account).
# Then we can read/write any sheet like a Python list.
# ─────────────────────────────────────────────────────────────────────

import gspread
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd
import streamlit as st
from config.settings import GOOGLE_SHEETS_CREDENTIALS, SPREADSHEET_NAME

_SCOPE = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]


@st.cache_resource(show_spinner=False)
def _get_spreadsheet():
    """
    Opens the Google Sheets spreadsheet once and caches it for the
    lifetime of the server process. Reused across all reruns — no
    repeated OAuth handshake means no per-call latency.
    """
    try:
        has_secrets = "gcp_service_account" in st.secrets
    except Exception:
        has_secrets = False

    if has_secrets:
        creds_dict = dict(st.secrets["gcp_service_account"])
        creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, _SCOPE)
    else:
        creds = ServiceAccountCredentials.from_json_keyfile_name(
            GOOGLE_SHEETS_CREDENTIALS, _SCOPE
        )

    client = gspread.authorize(creds)
    return client.open(SPREADSHEET_NAME)


def _connect():
    """Returns the cached spreadsheet, refreshing on auth error."""
    try:
        return _get_spreadsheet()
    except gspread.exceptions.APIError:
        # Token expired — bust cache and reconnect once
        _get_spreadsheet.clear()
        return _get_spreadsheet()


@st.cache_data(ttl=300, show_spinner=False)
def get_all_rows(sheet_name: str) -> list:
    """Cached for 5 minutes. Call get_all_rows.clear() after any write."""
    try:
        sheet = _connect().worksheet(sheet_name)
        return sheet.get_all_records()
    except Exception as e:
        st.error(f"Could not read {sheet_name}: {e}")
        return []


def _invalidate(sheet_name: str):
    """Clears the data cache for sheet_name so the next read is fresh."""
    get_all_rows.clear()


def add_row(sheet_name: str, row: list):
    try:
        _connect().worksheet(sheet_name).append_row(row)
        _invalidate(sheet_name)
        return True
    except Exception as e:
        st.error(f"Could not save to {sheet_name}: {e}")
        return False


def update_row(sheet_name: str, row_number: int, new_values: list):
    try:
        sheet = _connect().worksheet(sheet_name)
        for col, value in enumerate(new_values, start=1):
            sheet.update_cell(row_number, col, value)
        _invalidate(sheet_name)
        return True
    except Exception as e:
        st.error(f"Could not update row in {sheet_name}: {e}")
        return False


def delete_row(sheet_name: str, row_number: int):
    try:
        _connect().worksheet(sheet_name).delete_rows(row_number)
        _invalidate(sheet_name)
        return True
    except Exception as e:
        st.error(f"Could not delete from {sheet_name}: {e}")
        return False


def get_as_dataframe(sheet_name: str) -> pd.DataFrame:
    """
    Reads a sheet and returns it as a pandas DataFrame.
    """
    rows = get_all_rows(sheet_name)
    if rows:
        return pd.DataFrame(rows)
    return pd.DataFrame()


def log_activity(event_type: str, details: str):
    """
    Logs any activity to the command_log sheet.
    """
    from utils.date_utils import now_date_str, now_time_str
    add_row("command_log", [now_date_str(), now_time_str(), event_type, details])