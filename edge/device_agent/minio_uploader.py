"""
MinIO Uploader for Edge Node
Uploads violation snapshots and event video clips to MinIO object storage.
Mirrors the storage pattern used by alarms_kafka/consumer.py.
"""
import io
import logging
import threading
import time
from pathlib import Path
from typing import Optional, Dict

logger = logging.getLogger(__name__)


class MinIOUploader:
    """
    Uploads snapshots (JPEG bytes) and video clip files (MP4) to MinIO.
    All uploads are fire-and-forget (background thread) so they never
    block the main pipeline.
    """

    def __init__(
        self,
        endpoint: str = "localhost:9000",
        access_key: str = "minioadmin",
        secret_key: str = "minioadmin",
        bucket_snapshots: str = "snapshots",
        bucket_clips: str = "video-clips",
        secure: bool = False,
    ):
        self.endpoint = endpoint
        self.bucket_snapshots = bucket_snapshots
        self.bucket_clips = bucket_clips
        self._client = None
        self._lock = threading.Lock()

        self._stats: Dict = {
            "snapshots_uploaded": 0,
            "clips_uploaded": 0,
            "upload_errors": 0,
        }

        try:
            from minio import Minio
            self._client = Minio(
                endpoint,
                access_key=access_key,
                secret_key=secret_key,
                secure=secure,
            )
            self._ensure_bucket(bucket_snapshots)
            self._ensure_bucket(bucket_clips)
            logger.info(
                f"MinIO uploader connected: {endpoint} "
                f"(snapshots={bucket_snapshots}, clips={bucket_clips})"
            )
        except ImportError:
            logger.error("minio package not installed. Run: pip install minio")
        except Exception as exc:
            logger.warning(f"MinIO uploader init failed: {exc}. Snapshots/clips will not be uploaded.")
            self._client = None

    # ── Public API ────────────────────────────────────────────────────────────

    def upload_snapshot(
        self,
        jpeg_bytes: bytes,
        event_id: str,
        camera_id: str,
        timestamp: float,
    ) -> Optional[str]:
        """
        Upload a JPEG snapshot (non-blocking, runs in background thread).
        Returns the object name immediately (upload happens asynchronously).
        """
        if not self._client or not jpeg_bytes:
            return None

        object_name = self._snapshot_key(camera_id, event_id, timestamp)
        threading.Thread(
            target=self._upload_bytes,
            args=(jpeg_bytes, self.bucket_snapshots, object_name, "image/jpeg"),
            daemon=True,
            name=f"minio_snap_{event_id[:8]}",
        ).start()
        return object_name

    def upload_clip(self, local_path: str, event_id: str, camera_id: str, timestamp: float,
                    on_success=None) -> Optional[str]:
        """
        Upload an MP4 clip file after it has been written (non-blocking).
        Returns the object name immediately.

        on_success: optional callback invoked with the object name once the
        upload actually completes (used to register the clip URL with the backend).
        """
        if not self._client:
            return None

        object_name = self._clip_key(camera_id, event_id, timestamp)
        threading.Thread(
            target=self._upload_file,
            args=(local_path, self.bucket_clips, object_name, "video/mp4"),
            kwargs={"on_success": on_success},
            daemon=True,
            name=f"minio_clip_{event_id[:8]}",
        ).start()
        return object_name

    def snapshot_url(self, object_name: str) -> str:
        return f"http://{self.endpoint}/{self.bucket_snapshots}/{object_name}"

    def clip_url(self, object_name: str) -> str:
        return f"http://{self.endpoint}/{self.bucket_clips}/{object_name}"

    def get_stats(self) -> Dict:
        return dict(self._stats)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _ensure_bucket(self, bucket: str):
        try:
            if not self._client.bucket_exists(bucket):
                self._client.make_bucket(bucket)
                logger.info(f"MinIO: created bucket '{bucket}'")
        except Exception as exc:
            logger.warning(f"MinIO: could not ensure bucket '{bucket}': {exc}")

    def _upload_bytes(self, data: bytes, bucket: str, object_name: str, content_type: str):
        try:
            self._client.put_object(
                bucket, object_name,
                io.BytesIO(data), length=len(data),
                content_type=content_type,
            )
            with self._lock:
                self._stats["snapshots_uploaded"] += 1
            logger.debug(f"MinIO: uploaded snapshot → {bucket}/{object_name}")
        except Exception as exc:
            with self._lock:
                self._stats["upload_errors"] += 1
            logger.warning(f"MinIO: snapshot upload failed ({object_name}): {exc}")

    def _upload_file(self, local_path: str, bucket: str, object_name: str, content_type: str,
                     on_success=None):
        try:
            self._client.fput_object(bucket, object_name, local_path, content_type=content_type)
            with self._lock:
                self._stats["clips_uploaded"] += 1
            logger.debug(f"MinIO: uploaded clip → {bucket}/{object_name}")
            if on_success:
                try:
                    on_success(object_name)
                except Exception as cb_exc:
                    logger.warning(f"MinIO: clip on_success callback failed ({object_name}): {cb_exc}")
        except Exception as exc:
            with self._lock:
                self._stats["upload_errors"] += 1
            logger.warning(f"MinIO: clip upload failed ({object_name}): {exc}")

    @staticmethod
    def _snapshot_key(camera_id: str, event_id: str, ts: float) -> str:
        from datetime import datetime
        date = datetime.utcfromtimestamp(ts).strftime("%Y/%m/%d")
        return f"{camera_id}/{date}/{event_id}.jpg"

    @staticmethod
    def _clip_key(camera_id: str, event_id: str, ts: float) -> str:
        from datetime import datetime
        date = datetime.utcfromtimestamp(ts).strftime("%Y/%m/%d")
        return f"{camera_id}/{date}/{event_id}.mp4"
