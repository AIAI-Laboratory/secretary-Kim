"""Discord presentation cog for monitoring GitHub log channel mentions."""

from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from app.agent.models import AgentRequest
from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


class GithubLogCog(commands.Cog):
    """Cog that listens to the GitHub log channel and sends Vietnamese reminders."""

    def __init__(self, bot: Any) -> None:
        """Initialize GithubLogCog with parent bot client.

        Args:
            bot (Any): Parent MusicBot instance.
        """
        self.bot = bot

    async def _send_reminder(
        self,
        source_message: discord.Message,
        content: str | None,
        embed: discord.Embed | None,
    ) -> None:
        """Send the generated reminder to the configured target channel or reply.

        Args:
            source_message (discord.Message): Original GitHub log Discord message.
            content (str | None): Discord mention text to ping resolved members.
            embed (discord.Embed | None): Reminder embed payload.
        """
        notify_channel_id = settings.GITHUB_NOTIFY_CHANNEL_ID
        if notify_channel_id and notify_channel_id != source_message.channel.id:
            target_channel = self.bot.get_channel(notify_channel_id)
            if target_channel is None:
                try:
                    target_channel = await self.bot.fetch_channel(notify_channel_id)
                except Exception:  # noqa: BLE001
                    logger.warning(
                        "Could not fetch GITHUB_NOTIFY_CHANNEL_ID=%s; falling back to source channel.",
                        notify_channel_id,
                    )
                    target_channel = None

            if target_channel is not None:
                await target_channel.send(content=content, embed=embed)
                return

        await source_message.reply(
            content=content,
            embed=embed,
            mention_author=False,
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Inspect incoming messages in the GitHub log channel for @mentions.

        Args:
            message (discord.Message): Inbound Discord message event.
        """
        if self.bot.user and message.author.id == self.bot.user.id:
            return

        if (
            not settings.GITHUB_LOG_CHANNEL_ID
            or message.channel.id != settings.GITHUB_LOG_CHANNEL_ID
        ):
            return

        github_service = getattr(self.bot, "github_notification_service", None)
        if not github_service:
            logger.warning("GithubNotificationService is not configured on bot.")
            return

        event = github_service.parse_discord_message(message)
        if not event:
            return

        prompt = github_service.build_agent_prompt(event)
        agent_request = AgentRequest(
            user_id=str(message.author.id),
            user_name=getattr(message.author, "display_name", str(message.author)),
            guild_id=str(message.guild.id) if message.guild else None,
            channel_id=str(message.channel.id),
            content=prompt,
            discord_guild=message.guild,
            discord_member=(
                message.author if isinstance(message.author, discord.Member) else None
            ),
            forced_function_name="send_github_mention_reminder",
            metadata={"github_event": event},
        )

        try:
            response = await self.bot.kim_agent.process(agent_request)
            if (
                response.skill_used == "send_github_mention_reminder"
                and response.embed is not None
            ):
                content = response.content
                embed = response.embed
            else:
                logger.warning(
                    "Agent did not return expected GithubMentionSkill embed (skill_used=%s); using fallback.",
                    response.skill_used,
                )
                content, embed = github_service.build_fallback_message(event)

            await self._send_reminder(message, content, embed)
        except Exception:
            logger.exception(
                "Failed to send GitHub mention reminder for message %s", message.id
            )

    @app_commands.command(
        name="github_mapping",
        description="Inspect GitHub-to-Discord user mappings and member resolution status",
    )
    async def github_mapping(self, interaction: discord.Interaction) -> None:
        """Display all configured GitHub-to-Discord user mappings in the current server.

        Args:
            interaction (discord.Interaction): Slash command interaction context.
        """
        github_service = getattr(self.bot, "github_notification_service", None)
        if not github_service:
            await interaction.response.send_message(
                "❌ GitHub notification service is not initialized.",
                ephemeral=True,
            )
            return

        mappings = github_service.get_mappings()
        targets = github_service.resolve_targets(
            [m.github_username for m in mappings],
            interaction.guild,
        )

        lines = []
        for target in targets:
            status = "✅" if target.discord_user_id else "⚠️ Chưa tìm thấy trong server"
            lines.append(
                f"{status} **{target.mapping.full_name}** ({target.mapping.role}) — "
                f"GitHub: `{target.mapping.github_username}` → "
                f"Discord: `{target.mapping.discord_username}` ({target.mention_text})"
            )

        embed = discord.Embed(
            title="🔗 GitHub ↔ Discord Mapping",
            description="\n".join(lines) or "No mappings configured.",
            color=0x5865F2,
        )
        embed.set_footer(
            text=f"Monitored log channel ID: {settings.GITHUB_LOG_CHANNEL_ID or 'Disabled'}"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
