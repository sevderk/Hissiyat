"""Normalize one fictional thread page and up to two supplied reply pages."""

from datetime import datetime
import re

from app.core.polis import PRIVATE, UNSAFE
from app.core.research import MAX_POSTS, Record, publication_time

VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
COMMENT = re.compile(r"[A-Za-z0-9_.-]{1,128}")
ORIGIN = "https://youtube.example.invalid"
MAX_REPLY_PAGES = 2


def list_items(page: object, kind: str) -> list:
    if (not isinstance(page, dict) or page.get("kind") != kind or not isinstance(page.get("items"), list)
            or len(page["items"]) > MAX_POSTS):
        raise ValueError("Invalid fictional YouTube page.")
    return page["items"]


def normalize_comment(item: object, video_id: str, parent_id: str | None) -> Record | None:
    if not isinstance(item, dict) or item.get("kind") != "youtube#comment":
        return None
    cid, snippet = item.get("id"), item.get("snippet")
    if not isinstance(cid, str) or not COMMENT.fullmatch(cid) or not isinstance(snippet, dict):
        return None
    body = snippet.get("textDisplay")
    stamp = publication_time(snippet.get("publishedAt"))
    if (snippet.get("parentId") != parent_id or cid == parent_id or snippet.get("postId") is not None or
            snippet.get("videoId", video_id) != video_id or snippet.get("moderationStatus", "published") != "published" or
            snippet.get("imageUrl") or not isinstance(body, str) or not 1 <= len(body.strip()) <= 1000 or
            body.strip().casefold() in {"[deleted]", "[removed]"} or PRIVATE.search(body) or UNSAFE.search(body) or not stamp):
        return None
    video = f"{ORIGIN}/watch?v={video_id}"
    return Record(source="youtube_fixture", reference=f"{video}&lc={cid}", published_at=stamp,
                  body="", languages=(), kind="comment", thread_reference=f"{video}&lc={parent_id}" if parent_id else video)


def normalize_page(video_id: str, threads: object, reply_pages: dict[str, dict], start: datetime, end: datetime) -> list[Record]:
    # Each supplied page stands for a separate request in the proposed pilot.
    # Page tokens and reported reply counts cannot authorize another page.
    if (not VIDEO.fullmatch(video_id) or len(reply_pages) > MAX_REPLY_PAGES or
            start.utcoffset() is None or end.utcoffset() is None or start >= end):
        raise ValueError("Invalid fictional YouTube scope.")
    records = []
    seen = set()

    def add(record: Record) -> None:
        if start <= record.published_at < end and record.reference not in seen and len(records) < MAX_POSTS:
            records.append(record)
            seen.add(record.reference)

    for item in list_items(threads, "youtube#commentThreadListResponse"):
        snippet = item.get("snippet") if isinstance(item, dict) and item.get("kind") == "youtube#commentThread" else None
        if (not isinstance(snippet, dict) or snippet.get("isPublic") is not True or
                snippet.get("videoId") != video_id or snippet.get("postId") is not None):
            continue
        top = snippet.get("topLevelComment")
        parent = normalize_comment(top, video_id, None)
        if parent is None:
            continue
        add(parent)
        parent_id = top["id"]
        embedded = item.get("replies", {})
        inline = embedded.get("comments", []) if isinstance(embedded, dict) else []
        if not isinstance(inline, list) or len(inline) > MAX_POSTS:
            raise ValueError("Invalid fictional embedded replies.")
        extra = list_items(reply_pages[parent_id], "youtube#commentListResponse") if parent_id in reply_pages else []
        for reply in (*inline, *extra):
            record = normalize_comment(reply, video_id, parent_id)
            if record:
                add(record)
    return records
