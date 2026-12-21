import argparse
import base64
import csv
import io
import json
import logging
import asyncio
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.schemas.ocr import OcrConfig, OcrMeterResponse, OcrReading, OcrSettings

MODEL_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_MODEL_BYTES = 64 * 1024 * 1024
logger = logging.getLogger(__name__)


async def settings(db: AsyncSession) -> OcrSettings:
    config = (await db.execute(text(
        "SELECT model, min_confidence, saved_at FROM meta.meter_ocr_config WHERE id = 1"
    ))).mappings().one_or_none()
    models = dict((await db.execute(text(
        "SELECT name, uploaded_at FROM meta.meter_ocr_models ORDER BY name"
    ))).tuples().all())
    return OcrSettings(
        **(dict(config) if config else {}), models=list(models), model_uploaded_at=models,
        database=await db.scalar(text("SELECT current_database()")),
        engine_available=bool(shutil.which("tesseract")),
    )


async def recognize(db: AsyncSession, image: bytes, target: str) -> tuple[OcrMeterResponse, str | None]:
    if not image:
        return OcrMeterResponse(reason="no_image"), None
    engine = shutil.which("tesseract")
    if not engine:
        return OcrMeterResponse(reason="unavailable"), None
    active = (await db.execute(text(
        "SELECT model, min_confidence, weights FROM meta.meter_ocr_config "
        "JOIN meta.meter_ocr_models ON name = model WHERE id = 1"
    ))).one_or_none()
    if active is None:
        return OcrMeterResponse(reason="unavailable"), None
    config = OcrConfig(model=active.model, min_confidence=active.min_confidence)
    result = await run_in_threadpool(run_tesseract, image, target, engine, config, active.weights)
    return result, active.model


def run_tesseract(image: bytes, target: str, engine: str, config: OcrConfig, weights: bytes) -> OcrMeterResponse:
    if len(image) > MAX_IMAGE_BYTES or not image.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return OcrMeterResponse(reason="unreadable")
    try:
        with TemporaryDirectory() as directory:
            (Path(directory) / f"{config.model}.traineddata").write_bytes(weights)
            run = subprocess.run(
                [engine, "stdin", "stdout", "--tessdata-dir", directory, "-l", config.model,
                 "--psm", "7", "-c", "tessedit_char_whitelist=0123456789.,", "tsv"],
                input=image, capture_output=True, timeout=8, check=True,
            )
        rows = csv.DictReader(io.StringIO(run.stdout.decode("utf-8")), delimiter="\t")
        words = [row for row in rows if row["text"].strip()]
        if len(words) == 1:
            raw = words[0]["text"].strip()
            confidence = float(words[0]["conf"]) / 100
            if re.fullmatch(r"[0-9]{1,9}(?:[.,][0-9]{1,3})?", raw) and config.min_confidence <= confidence <= 1:
                value = float(raw.replace(",", "."))
                reading = {"detected_start_hours" if target == "start" else "detected_end_hours": value}
                return OcrMeterResponse(success=True, extracted_data=OcrReading(hour_meter_photo_confidence=confidence, **reading))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        logger.warning("Meter OCR could not process the image", exc_info=True)
    return OcrMeterResponse(reason="unreadable")


def decode_image(value: str | None) -> bytes:
    if not value or not value.strip():
        return b""
    if value.startswith("data:image/") and ";base64," in value:
        value = value.split(";base64,", 1)[1]
    return base64.b64decode(value, validate=True)


async def recognize_cli(image: bytes, target: str) -> OcrMeterResponse:
    from app.core.database import AsyncSessionLocal, engine

    try:
        async with AsyncSessionLocal() as db:
            result, _ = await recognize(db, image, target)
            return result
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Read an hour meter with the OCR model configured in ERP")
    parser.add_argument("image", type=Path, nargs="?")
    parser.add_argument("--target", choices=["start", "stop"], default="stop")
    args = parser.parse_args()
    image = b""
    if args.image and args.image.is_file():
        with args.image.open("rb") as source:
            image = source.read(MAX_IMAGE_BYTES + 1)
    print(json.dumps(asyncio.run(recognize_cli(image, args.target)).model_dump(by_alias=True)))


if __name__ == "__main__":
    main()
