"""Execution side of the local cinematic queue.

Rendering, audio budgeting, publishing, and the background worker live here;
jobs and leases live in :mod:`cinematic_queue_store`.
"""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Any

import cinematic
import cinematic_pack
import cinematic_publish
import cinematic_voice
import providers
from cinematic_queue_common import (DEFAULT_MUSIC_USD, DEFAULT_TTS_USD,
                                    SOCIAL_TYPES, CinematicQueueError,
                                    _env_float, _project_store, _utcnow)


class CinematicQueueRunMixin:
    # -- execution --------------------------------------------------------
    def _project(self, project_id: str) -> dict:
        store = self.project_store or _project_store()
        return store.get_project(project_id)

    def _providers(self):
        return self.provider_store or providers.ProviderStore(self.db_path)

    def _log(self, directory: Path, message: str) -> None:
        path = directory / "queue.log"
        try:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"{_utcnow()} {message}\n")
        except OSError:
            pass

    def _progress(self, job_id: str):
        def report(percent: float, stage: str) -> None:
            self.update(
                job_id,
                progress=max(0.0, min(100.0, round(float(percent), 1))),
                stage=str(stage),
                heartbeat_at=_utcnow(),
            )

        return report

    def _monitor_frames(
        self, job_id: str, directory: Path, expected: int, stop: threading.Event
    ) -> None:
        frames_dir = directory / "frames"
        while not stop.wait(1.0):
            count = len(list(frames_dir.glob("*.png"))) if frames_dir.is_dir() else 0
            percent = 5.0 + 80.0 * min(1.0, count / max(1, expected))
            self.update(
                job_id,
                frames_rendered=count,
                frames_expected=expected,
                progress=round(percent, 1),
                stage="rendering frames",
                heartbeat_at=_utcnow(),
            )

    def _audio_estimate(
        self, spec: dict, directory: Path, voice: bool, music: bool
    ) -> dict:
        kind = str(spec.get("type") or "").lower()
        if kind not in SOCIAL_TYPES:
            return {
                "tts_tracks": 0, "music_tracks": 0,
                "tts_usd": 0.0, "music_usd": 0.0, "estimated_cost": 0.0,
                "reservation": None, "decision": {"code": "free",
                                                  "message": "not a social cinematic"},
            }
        audio = spec.get("audio") or {}
        voice_cfg = audio.get("voice") or {}
        music_cfg = audio.get("music") or {}
        tts_usd = float(
            voice_cfg.get("estimated_cost_usd")
            or _env_float("DEX_CINEMATIC_TTS_USD_PER_TRACK", DEFAULT_TTS_USD)
        )
        music_usd = float(
            music_cfg.get("estimated_cost_usd")
            or _env_float("DEX_CINEMATIC_MUSIC_USD", DEFAULT_MUSIC_USD)
        )
        missing_voice = 0
        if voice and voice_cfg.get("enabled", True):
            for beat in spec.get("beats") or []:
                if not isinstance(beat, dict) or not str(beat.get("narration") or "").strip():
                    continue
                path = directory / "audio" / f"vo-{beat.get('id')}.mp3"
                if not path.is_file() or path.stat().st_size == 0:
                    missing_voice += 1
        missing_music = 0
        if music and music_cfg.get("enabled", True):
            path = directory / "audio" / "music.mp3"
            if not path.is_file() or path.stat().st_size == 0:
                missing_music = 1
        estimated = round(missing_voice * tts_usd + missing_music * music_usd, 6)
        return {
            "tts_tracks": missing_voice,
            "music_tracks": missing_music,
            "tts_usd": tts_usd,
            "music_usd": music_usd,
            "estimated_cost": estimated,
            "reservation": None,
            "decision": {"code": "free", "message": "no new audio tracks"},
        }

    def _reserve_audio(
        self, job: dict, spec: dict, directory: Path
    ) -> dict:
        estimate = self._audio_estimate(
            spec, directory, bool(job.get("voice")), bool(job.get("music"))
        )
        if estimate["estimated_cost"] <= 0:
            self.update(job["job_id"], budget_json=json.dumps(estimate))
            return estimate
        project = self._project(job["project_id"])
        blueprint = project.get("blueprint") or {}
        budget_job_id = (
            f"cinematic-{job['job_id']}-{uuid.uuid4().hex[:8]}"
        )
        audio_cfg = spec.get("audio") or {}
        voice_model = ((audio_cfg.get("voice") or {}).get("model")
                       or cinematic_voice.DEFAULT_TTS_MODEL)
        music_model = ((audio_cfg.get("music") or {}).get("model")
                       or cinematic_voice.DEFAULT_MUSIC_MODEL)
        models = [model for model in (voice_model, music_model) if model]
        reservation = self._providers().reserve(
            blueprint,
            project_id=job["project_id"],
            job_id=budget_job_id,
            role="audio",
            category="audio",
            estimated_cost=estimate["estimated_cost"],
            note=f"cinematic queue {job['cinematic_id']}",
            provider_override="atlascloud",
            model_override=" + ".join(models)[:200] or "cinematic-audio",
        )
        estimate["reservation"] = reservation
        estimate["decision"] = reservation.get("decision") or {}
        estimate["budget_job_id"] = budget_job_id
        self.update(
            job["job_id"],
            budget_job_id=budget_job_id,
            budget_json=json.dumps(estimate),
        )
        return estimate

    def _settle_audio(self, job: dict, estimate: dict, evidence: dict,
                      *, success: bool) -> None:
        reservation = estimate.get("reservation")
        if not reservation:
            return
        budget_job_id = estimate.get("budget_job_id") or job.get("budget_job_id")
        if not budget_job_id:
            return
        actual = 0.0
        if success:
            tracks = ((evidence.get("voice") or {}).get("tracks") or [])
            new_voice = sum(1 for track in tracks if not track.get("reused"))
            music_result = (evidence.get("music") or {}).get("result") or {}
            new_music = 1 if music_result and not music_result.get("reused") else 0
            actual = round(
                new_voice * float(estimate.get("tts_usd") or 0.0)
                + new_music * float(estimate.get("music_usd") or 0.0),
                6,
            )
        self._providers().settle(
            job["project_id"], budget_job_id, actual,
            status="completed" if success else "failed",
            note=f"cinematic queue {job['cinematic_id']}",
        )

    def _execute_publish(self, job: dict) -> dict:
        job_id = job["job_id"]
        directory = None
        try:
            project = self._project(job["project_id"])
            project_dir = Path(project["directory"]).resolve()
            cinematic_dir = project_dir / "cinematics" / job["cinematic_id"]
            directory = cinematic_dir if cinematic_dir.is_dir() else project_dir
            self._log(
                directory,
                f"job {job_id} publish started: {job.get('pack_id')} "
                f"-> {job.get('platform')}",
            )
            self.update(job_id, stage="publish gate", progress=5.0,
                        heartbeat_at=_utcnow())
            receipt = cinematic_publish.execute(project_dir, dict(job))
            self.update(
                job_id,
                status="completed",
                progress=100.0,
                stage="published",
                finished_at=_utcnow(),
                heartbeat_at=_utcnow(),
                receipt_path=receipt.get("receipt_path"),
                result_json=json.dumps(receipt),
                error="",
            )
            self._log(directory, f"job {job_id} published: {receipt.get('id')}")
            return self.get(job_id)
        except Exception as exc:  # noqa: BLE001
            if directory is not None:
                self._log(directory, f"job {job_id} publish failed: {exc}")
            retry = not isinstance(exc, cinematic_publish.PublishBlocked)
            return self.fail(job_id, str(exc), retry=retry)

    def execute(self, job: dict) -> dict:
        job_id = job["job_id"]
        if job.get("kind") == "publish":
            return self._execute_publish(job)
        directory = None
        estimate: dict = {}
        try:
            project = self._project(job["project_id"])
            directory = (
                Path(project["directory"]) / "cinematics" / job["cinematic_id"]
            )
            spec_path = directory / "cinematic.json"
            if not spec_path.is_file():
                raise CinematicQueueError(
                    f"cinematic spec not found: {job['cinematic_id']}"
                )
            spec = cinematic.load_spec(spec_path)
            self._log(directory, f"job {job_id} started ({job['status']})")
            self.update(job_id, stage="budget", progress=2.0,
                        heartbeat_at=_utcnow())
            estimate = self._reserve_audio(job, spec, directory)
            self.update(job_id, stage="starting render", progress=5.0,
                        heartbeat_at=_utcnow())
            kind = str(spec.get("type") or "").lower()
            report = self._progress(job_id)
            if kind in SOCIAL_TYPES:
                evidence = self.social_fn(
                    spec_path, project["directory"], directory,
                    voice=bool(job.get("voice")), music=bool(job.get("music")),
                    progress=report,
                )
            else:
                expected = 0
                plan_path = directory / "render-plan.json"
                if plan_path.is_file():
                    try:
                        expected = int(json.loads(
                            plan_path.read_text(encoding="utf-8")
                        ).get("total_frames") or 0)
                    except (OSError, ValueError, json.JSONDecodeError):
                        expected = 0
                stop = threading.Event()
                monitor = None
                if expected > 0:
                    monitor = threading.Thread(
                        target=self._monitor_frames,
                        args=(job_id, directory, expected, stop),
                        daemon=True,
                    )
                    monitor.start()
                try:
                    evidence = self.render_fn(
                        directory,
                        renderer=job.get("renderer"),
                        samples=job.get("samples"),
                        timeout=int(job.get("timeout") or 7200),
                        progress=report,
                    )
                finally:
                    stop.set()
                    if monitor is not None:
                        monitor.join(timeout=2)
            if not isinstance(evidence, dict):
                raise CinematicQueueError("renderer returned no evidence")
            self.complete(job_id, evidence)
            if job.get("pack"):
                try:
                    packed = cinematic_pack.build_pack(
                        project["directory"], directory)
                    self.update(
                        job_id, pack_path=packed["path"],
                        pack_status="completed")
                    self._log(directory, f"job {job_id} pack {packed['path']}")
                except Exception as exc:  # noqa: BLE001
                    self.update(job_id, pack_status="failed",
                                error=f"pack failed: {exc}")
                    self._log(directory, f"job {job_id} pack failed: {exc}")
            try:
                self._settle_audio(job, estimate, evidence, success=True)
            except Exception as exc:  # noqa: BLE001
                self.update(job_id, error=f"budget settle failed: {exc}")
            self._log(
                directory,
                f"job {job_id} completed: {evidence.get('video', {}).get('sha256', '')}",
            )
            return self.get(job_id)
        except Exception as exc:  # noqa: BLE001
            if directory is not None:
                self._log(directory, f"job {job_id} failed: {exc}")
            try:
                if estimate:
                    self._settle_audio(job, estimate, {}, success=False)
            except Exception:  # noqa: BLE001
                pass
            retry = not isinstance(exc, providers.BudgetBlocked)
            return self.fail(job_id, str(exc), retry=retry)

    def process_due(self, limit: int | None = None) -> list[dict]:
        completed = []
        while limit is None or len(completed) < max(1, int(limit)):
            job = self.claim_next()
            if job is None:
                break
            completed.append(self.execute(job))
        return completed

    # -- background worker ------------------------------------------------
    def start_worker(self) -> bool:
        if not self.autostart:
            return False
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._worker_loop, name="cinematic-queue", daemon=True
            )
            self._thread.start()
            return True

    def stop_worker(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread:
            thread.join(timeout=3)
        self._thread = None

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            try:
                job = self.claim_next()
                if job is not None:
                    self.execute(job)
                    continue
            except Exception as exc:  # noqa: BLE001
                print(f"cinematic queue worker error: {exc}", flush=True)
            self._stop.wait(self.poll_seconds)

    # -- log --------------------------------------------------------------
    def log_tail(self, job_id: str, lines: int = 40) -> str:
        job = self.get(job_id)
        project = self._project(job["project_id"])
        directory = (
            Path(project["directory"]) / "cinematics" / job["cinematic_id"]
        )
        candidates = [
            directory / "queue.log",
            directory / "blender.log",
            directory / "ffmpeg-encode.log",
            directory / "audio-mix.log",
            directory / "concat.log",
        ]
        candidates = [path for path in candidates if path.is_file()]
        if not candidates:
            return job.get("error") or ""
        latest = max(candidates, key=lambda path: path.stat().st_mtime)
        try:
            content = latest.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"could not read log: {exc}"
        tail = content.splitlines()[-max(1, int(lines)):]
        return "\n".join(tail)

