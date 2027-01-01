"""Modelos ORM de PAH (fase 1). Se exportan para Alembic y la API."""

from app.models.activity import ActivityDaily, AuditEvent, PilatesSession
from app.models.analytics import ClimateDaily, ClimateInterval, EnergyDaily
from app.models.auth import User, UserSession
from app.models.base import Base
from app.models.ingestion import CollectionCursor, CollectionRun, StateEvent
from app.models.mobility import (
    DetectedStop,
    KnownZone,
    LocationSample,
    Place,
    PlaceCandidate,
    PlaceCorrection,
    Visit,
)
from app.models.reports import AppSetting, Report
from app.models.sources import DataSource, Entity
from app.models.weather import WeatherDaily

__all__ = [
    "ActivityDaily",
    "AppSetting",
    "AuditEvent",
    "Base",
    "ClimateDaily",
    "ClimateInterval",
    "CollectionCursor",
    "CollectionRun",
    "DataSource",
    "DetectedStop",
    "EnergyDaily",
    "Entity",
    "KnownZone",
    "LocationSample",
    "PilatesSession",
    "Place",
    "PlaceCandidate",
    "PlaceCorrection",
    "Report",
    "StateEvent",
    "User",
    "UserSession",
    "Visit",
    "WeatherDaily",
]
