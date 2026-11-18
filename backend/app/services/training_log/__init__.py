"""Training-data log for a self-hosted model to replace Muse (DECISIONS.md D119)."""

from app.services.training_log.recorder import (
    TRAINING_LOG_ENV,
    configure,
    current_store,
    enabled,
    record,
    training_scope,
    wanted,
)
from app.services.training_log.store import TrainingLogStore

__all__ = ["TRAINING_LOG_ENV", "TrainingLogStore", "configure", "current_store", "enabled", "record",
           "training_scope", "wanted"]
