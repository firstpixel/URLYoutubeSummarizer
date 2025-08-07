import sys
from urllib.parse import urlparse, parse_qs
import re

def extract_youtube_id(url):
    if "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0].split("&")[0]
    elif "youtube.com/shorts/" in url:
        return url.split("shorts/")[1].split("?")[0].split("&")[0]
    elif "youtube.com" in url:
        if "v=" in url:
            # Regular watch URL
            return url.split("v=")[1].split("&")[0]
        elif "/embed/" in url:
            # Embed URL format
            return url.split("/embed/")[1].split("?")[0].split("&")[0]
        elif "/v/" in url:
            # Another format
            return url.split("/v/")[1].split("?")[0].split("&")[0]
    return None

# Use a known TED talk with captions
url = "https://www.youtube.com/watch?v=UF8uR6Z6KLc"
video_id = extract_youtube_id(url)
print(f"Video ID: {video_id}")

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
    available_langs = [t.language_code for t in transcript_list._manually_created_transcripts.values()]
    print(f"Available languages: {available_langs}")
    
    transcript = YouTubeTranscriptApi.get_transcript(video_id)
    print(f"First 3 transcript entries:")
    for entry in transcript[:3]:
        print(entry)
except Exception as e:
    print(f"Error: {e}")
