"""Dependency injection container configuration for Secretary Kim."""

from dependency_injector import containers, providers

from app.agent.context import ContextEngine
from app.agent.core import KimAgent
from app.agent.registry import SkillRegistry
from app.agent.skills.attendance_skill import AttendanceSkill
from app.agent.skills.event_skill import EventSkill
from app.agent.skills.gacha_skill import GachaSkill
from app.agent.skills.github_mention_skill import GithubMentionSkill
from app.agent.skills.music_skill import MusicSkill
from app.presentation.discord_bot import MusicBot
from app.services.attendance import AttendanceService
from app.services.database import DatabaseService
from app.services.event import EventService
from app.services.gacha import GachaService
from app.services.github_notification import GithubNotificationService
from app.services.music import MusicService
from app.services.pixellab import PixelLabService
from app.services.pomodoro import PomodoroService
from app.services.task import TaskService


class Container(containers.DeclarativeContainer):
    """Inversion of control container wiring all application dependencies."""

    wiring_config = containers.WiringConfiguration(modules=["app.main"])

    # Core business services
    db_service = providers.Singleton(DatabaseService)

    pixellab_service = providers.Singleton(PixelLabService)

    gacha_service = providers.Singleton(
        GachaService, db_service=db_service, pixellab_service=pixellab_service
    )

    pomodoro_service = providers.Singleton(
        PomodoroService, db_service=db_service, gacha_service=gacha_service
    )

    music_service = providers.Singleton(MusicService)

    event_service = providers.Singleton(EventService)

    task_service = providers.Singleton(TaskService)

    attendance_service = providers.Singleton(AttendanceService, db_service=db_service)

    github_notification_service = providers.Singleton(GithubNotificationService)

    # Agent core components
    skill_registry = providers.Singleton(SkillRegistry)

    context_engine = providers.Singleton(ContextEngine)

    # Agent skills
    music_skill = providers.Singleton(MusicSkill, music_service=music_service)

    event_skill = providers.Singleton(EventSkill, event_service=event_service)

    gacha_skill = providers.Singleton(
        GachaSkill, gacha_service=gacha_service, pomodoro_service=pomodoro_service
    )

    attendance_skill = providers.Singleton(
        AttendanceSkill, attendance_service=attendance_service
    )

    github_mention_skill = providers.Singleton(
        GithubMentionSkill, github_service=github_notification_service
    )

    # Central AI Agent
    kim_agent = providers.Singleton(
        KimAgent, skill_registry=skill_registry, context_engine=context_engine
    )

    discord_bot = providers.Singleton(
        MusicBot,
        kim_agent=kim_agent,
        music_service=music_service,
        event_service=event_service,
        task_service=task_service,
        db_service=db_service,
        gacha_service=gacha_service,
        pomodoro_service=pomodoro_service,
        attendance_service=attendance_service,
        github_notification_service=github_notification_service,
    )
