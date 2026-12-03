"""Uploads a finished video to your YouTube channel with the YouTube Data API.

The video is marked "made for kids" through the API. Default privacy is private,
so you can watch and listen before you publish it in YouTube Studio.
"""
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def get_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token_file, secret_file = ROOT / "token.json", ROOT / "client_secret.json"
    creds = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secret_file.exists():
                raise SystemExit(
                    "client_secret.json is missing. Follow the Google setup steps in README.md first."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
            creds = flow.run_local_server(port=0)  # opens your browser once
        token_file.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def upload(video_path, meta, thumb_path=None, privacy="private"):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = get_service()
    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": "10",  # Music
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": True},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response, retries = None, 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                print(f"  uploaded {int(status.progress() * 100)}%", flush=True)
        except HttpError as err:
            if err.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                time.sleep(2 ** retries)
            else:
                raise
    video_id = response["id"]

    if thumb_path:
        try:
            yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumb_path))).execute()
        except Exception as err:  # custom thumbnails need a verified channel
            print(f"  thumbnail not set ({err}). You can add it in YouTube Studio.")
    return video_id
