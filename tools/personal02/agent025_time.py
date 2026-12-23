"""Explicit product-time validity; never changes auth/consent/security clocks."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo
MONTHS={'января':1,'февраля':2,'марта':3,'апреля':4,'мая':5,'июня':6,'июля':7,'августа':8,'сентября':9,'октября':10,'ноября':11,'декабря':12}

def deadline(text):
    if not re.search(r'\bдо\b',text,re.I):return None,'UNBOUNDED'
    zone='Europe/Moscow' if re.search(r'по Москве|мск|Europe/Moscow',text,re.I) else 'UTC' if re.search(r'\bUTC\b',text) else None
    iso=re.search(r'\bдо\s+(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2}))?)',text)
    if iso:
        value=iso[1]
        if 'T' not in value:return value,'UNKNOWN'
        try:return datetime.fromisoformat(value.replace('Z','+00:00')).isoformat(),'EXACT'
        except ValueError:return None,'UNKNOWN'
    m=re.search(r'\bдо\s+(\d{1,2}):(\d{2})\s+(\d{1,2})\s+('+'|'.join(MONTHS)+r')\s+(\d{4})\s*(?:года|г\.)?',text,re.I)
    if not m or zone is None:return None,'UNKNOWN'
    try:return datetime(int(m[5]),MONTHS[m[4].lower()],int(m[3]),int(m[1]),int(m[2]),tzinfo=ZoneInfo(zone)).isoformat(),'EXACT'
    except ValueError:return None,'UNKNOWN'

def state(value,now,availability='DECLARED'):
    if not value:return 'UNKNOWN'
    try:
        end=datetime.fromisoformat(value)
        if end.tzinfo is not None:return 'EXPIRED' if now>=end else 'VALID'
    except ValueError:pass
    # Old date-only records remain conservative, with no manufactured instant.
    from datetime import date,timedelta,timezone
    try:return 'EXPIRED' if now.astimezone(timezone.utc).date()>date.fromisoformat(value)+timedelta(days=1) else 'UNKNOWN'
    except ValueError:return 'UNKNOWN'
