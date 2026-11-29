"""Service for mapping GitHub mentions to Discord users and formatting reminders."""

import re
from collections.abc import Sequence
from typing import Any

import discord

from app.core.logger import get_logger
from app.domain.models.github import (
    GitHubMentionEvent,
    GitHubUserMapping,
    ResolvedMentionTarget,
)

logger = get_logger(__name__)

# GitHub username rules: 1-39 alphanumeric chars or single hyphens, not starting/ending with hyphen.
GITHUB_MENTION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_.-])@([A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})(?![A-Za-z0-9_-])"
)
GITHUB_URL_PATTERN = re.compile(r"https?://github\.com/[^\s)>\]]+")

DEFAULT_GITHUB_USER_MAPPINGS: tuple[GitHubUserMapping, ...] = (
    GitHubUserMapping(
        full_name="Hữu An",
        role="AI Researcher",
        github_username="huuannnn",
        discord_username="huuannnn",
    ),
    GitHubUserMapping(
        full_name="Nhật Duy",
        role="AI Engineer",
        github_username="mainhatduy",
        discord_username="myduy0710",
    ),
    GitHubUserMapping(
        full_name="Thái Khôi",
        role="AI Researcher",
        github_username="ntkhoi2810",
        discord_username="oct28th.khoi",
    ),
    GitHubUserMapping(
        full_name="Trọng Nguyễn",
        role="AI Engineer",
        github_username="htrnguyen",
        discord_username="htrnguyen04",
    ),
    GitHubUserMapping(
        full_name="Chí Trung",
        role="AI Engineer",
        github_username="truni46",
        discord_username="chitrung46",
    ),
    GitHubUserMapping(
        full_name="Kiều Thanh",
        role="Business Analyst",
        github_username="DoThanh1611",
        discord_username="kthen_cuti",
    ),
    GitHubUserMapping(
        full_name="Tiến Đạt",
        role="DevOps Engineer",
        github_username="datvn21",
        discord_username="whojsdat",
    ),
    GitHubUserMapping(
        full_name="Đăng Khoa",
        role="Software Engineer",
        github_username="ndk-303",
        discord_username="kaizzz_303",
    ),
    GitHubUserMapping(
        full_name="Việt Nghĩa",
        role="Software Engineer",
        github_username="vietngia249",
        discord_username="vietngia249",
    ),
)


class GithubNotificationService:
    """Parse GitHub log messages, resolve Discord targets, and format notifications."""

    def __init__(self, mappings: Sequence[GitHubUserMapping] | None = None) -> None:
        """Initialize the service with GitHub-to-Discord user mappings.

        Args:
            mappings (Sequence[GitHubUserMapping] | None): Custom mappings list.
                Defaults to DEFAULT_GITHUB_USER_MAPPINGS.
        """
        active_mappings = (
            mappings if mappings is not None else DEFAULT_GITHUB_USER_MAPPINGS
        )
        self._mappings: list[GitHubUserMapping] = list(active_mappings)
        self._mappings_by_github: dict[str, GitHubUserMapping] = {
            item.github_username.lower(): item for item in self._mappings
        }

    def get_mappings(self) -> list[GitHubUserMapping]:
        """Return all configured GitHub-to-Discord user mappings.

        Returns:
            list[GitHubUserMapping]: Copy of configured user mappings.
        """
        return list(self._mappings)

    def get_mapping_by_github(self, github_username: str) -> GitHubUserMapping | None:
        """Look up a mapping entry by GitHub username (case-insensitive).

        Args:
            github_username (str): GitHub handle with or without leading '@'.

        Returns:
            GitHubUserMapping | None: Matching mapping if configured, else None.
        """
        clean_handle = github_username.lstrip("@").strip().lower()
        return self._mappings_by_github.get(clean_handle)

    def extract_github_mentions(self, text: str) -> list[str]:
        """Extract unique mapped GitHub usernames mentioned via '@' in text.

        Args:
            text (str): Raw text from message content or embeds.

        Returns:
            list[str]: Ordered list of canonical GitHub usernames from the mapping table.
        """
        if not text:
            return []

        found: list[str] = []
        seen: set[str] = set()
        for match in GITHUB_MENTION_PATTERN.finditer(text):
            handle = match.group(1)
            mapping = self._mappings_by_github.get(handle.lower())
            if mapping and mapping.github_username.lower() not in seen:
                seen.add(mapping.github_username.lower())
                found.append(mapping.github_username)
        return found

    def extract_message_parts(
        self, content: str, embeds: Sequence[Any]
    ) -> tuple[str, str | None, str, str | None, str]:
        """Extract structured title, author, comment body, URL, and raw text.

        Args:
            content (str): Plain Discord message content.
            embeds (Sequence[Any]): Discord message embeds attached by GitHub webhooks/bots.

        Returns:
            tuple[str, str | None, str, str | None, str]: Tuple containing
                (title, author, comment_body, source_url, raw_text).
        """
        title = ""
        author: str | None = None
        source_url: str | None = None
        blocks: list[str] = []
        mention_blocks: list[str] = []

        clean_content = (content or "").strip()
        if clean_content:
            blocks.append(clean_content)
            if self.extract_github_mentions(clean_content):
                mention_blocks.append(clean_content)

        for embed in embeds or []:
            embed_title = (getattr(embed, "title", None) or "").strip()
            if embed_title and not title:
                title = embed_title

            embed_author = getattr(embed, "author", None)
            embed_author_name = (
                (getattr(embed_author, "name", None) or "").strip()
                if embed_author
                else ""
            )
            if embed_author_name and not author:
                author = embed_author_name

            embed_url = (getattr(embed, "url", None) or "").strip()
            if embed_url and not source_url:
                source_url = embed_url

            embed_desc = (getattr(embed, "description", None) or "").strip()
            if embed_desc:
                blocks.append(embed_desc)
                if self.extract_github_mentions(embed_desc):
                    mention_blocks.append(embed_desc)

            for field in getattr(embed, "fields", None) or []:
                field_name = (getattr(field, "name", None) or "").strip()
                field_value = (getattr(field, "value", None) or "").strip()
                field_text = (
                    f"{field_name}: {field_value}"
                    if field_name and field_value
                    else (field_value or field_name)
                )
                if field_text:
                    blocks.append(field_text)
                    if self.extract_github_mentions(field_text):
                        mention_blocks.append(field_text)

            if embed_title:
                blocks.append(embed_title)
                if self.extract_github_mentions(embed_title) and not mention_blocks:
                    mention_blocks.append(embed_title)

        raw_text = "\n\n".join(blocks).strip()
        comment_body = (
            "\n\n".join(mention_blocks).strip() if mention_blocks else raw_text
        )

        if not source_url and raw_text:
            url_match = GITHUB_URL_PATTERN.search(raw_text)
            if url_match:
                source_url = url_match.group(0)

        if not title and blocks:
            title = blocks[0].splitlines()[0][:120]

        return title, author, comment_body, source_url, raw_text

    def resolve_discord_member(
        self, mapping: GitHubUserMapping, guild: Any
    ) -> tuple[int | None, str]:
        """Resolve a mapped Discord username to a guild member ID and mention tag.

        Args:
            mapping (GitHubUserMapping): Team member GitHub/Discord mapping.
            guild (Any): Discord Guild object containing cached members.

        Returns:
            tuple[int | None, str]: Resolved member ID (or None) and mention text.
        """
        if mapping.discord_user_id:
            return mapping.discord_user_id, f"<@{mapping.discord_user_id}>"

        if not guild:
            return None, f"@{mapping.discord_username}"

        target_username = mapping.discord_username.strip().lower()
        members = getattr(guild, "members", None) or []

        for member in members:
            member_name = (getattr(member, "name", None) or "").strip().lower()
            if member_name == target_username:
                return member.id, f"<@{member.id}>"

        for member in members:
            global_name = (getattr(member, "global_name", None) or "").strip().lower()
            display_name = (getattr(member, "display_name", None) or "").strip().lower()
            if target_username in (global_name, display_name):
                return member.id, f"<@{member.id}>"

        get_member_named = getattr(guild, "get_member_named", None)
        if callable(get_member_named):
            named_member = get_member_named(mapping.discord_username)
            if named_member is not None:
                return named_member.id, f"<@{named_member.id}>"

        logger.warning(
            "Could not resolve Discord user '%s' (GitHub: @%s) in guild.",
            mapping.discord_username,
            mapping.github_username,
        )
        return None, f"@{mapping.discord_username}"

    def resolve_targets(
        self, github_usernames: Sequence[str], guild: Any
    ) -> list[ResolvedMentionTarget]:
        """Resolve multiple GitHub usernames into Discord mention targets.

        Args:
            github_usernames (Sequence[str]): Matched GitHub handles.
            guild (Any): Discord Guild object used for member lookup.

        Returns:
            list[ResolvedMentionTarget]: List of resolved Discord targets.
        """
        targets: list[ResolvedMentionTarget] = []
        for username in github_usernames:
            mapping = self.get_mapping_by_github(username)
            if not mapping:
                continue
            member_id, mention_text = self.resolve_discord_member(mapping, guild)
            targets.append(
                ResolvedMentionTarget(
                    mapping=mapping,
                    discord_user_id=member_id,
                    mention_text=mention_text,
                )
            )
        return targets

    def parse_discord_message(self, message: Any) -> GitHubMentionEvent | None:
        """Parse a Discord message from the GitHub log channel for mapped mentions.

        Args:
            message (Any): Incoming Discord message object.

        Returns:
            GitHubMentionEvent | None: Structured event if at least one mapped
                GitHub user was mentioned, otherwise None.
        """
        content = getattr(message, "content", "") or ""
        embeds = getattr(message, "embeds", None) or []
        title, author, comment_body, source_url, raw_text = self.extract_message_parts(
            content, embeds
        )

        mentioned_users = self.extract_github_mentions(raw_text)
        if not mentioned_users:
            return None

        guild = getattr(message, "guild", None)
        targets = self.resolve_targets(mentioned_users, guild)
        if not targets:
            return None

        return GitHubMentionEvent(
            title=title,
            author=author,
            comment_body=comment_body,
            source_url=source_url,
            raw_text=raw_text,
            mentioned_github_users=mentioned_users,
            targets=targets,
        )

    def build_agent_prompt(self, event: GitHubMentionEvent) -> str:
        """Build the natural language prompt sent to KimAgent for reminder generation.

        Args:
            event (GitHubMentionEvent): Parsed GitHub mention event context.

        Returns:
            str: Instruction prompt for Gemini Function Calling.
        """
        target_descriptions = ", ".join(
            f"{t.mapping.full_name} ({t.mapping.role}, GitHub @{t.mapping.github_username})"
            for t in event.targets
        )
        return (
            "Hãy đọc thông tin log/comment từ GitHub dưới đây và gọi function "
            "`send_github_mention_reminder` để tạo một lời nhắc việc ngắn gọn, rõ ràng, "
            "lịch sự bằng tiếng Việt cho người được @mention.\n\n"
            f"- Sự kiện GitHub: {event.title or 'GitHub Activity'}\n"
            f"- Người gửi/Author: {event.author or 'Không rõ'}\n"
            f"- Người được nhắc: {target_descriptions}\n"
            f"- Link: {event.source_url or 'Không có'}\n"
            f"- Nội dung comment/log:\n{event.comment_body[:1500]}"
        )

    def build_reminder_embed(
        self,
        event: GitHubMentionEvent,
        vietnamese_reminder: str,
        action_type: str | None = None,
        is_fallback: bool = False,
    ) -> tuple[str, discord.Embed]:
        """Build the Discord mention text and Embed for a GitHub mention reminder.

        Args:
            event (GitHubMentionEvent): Parsed GitHub mention event.
            vietnamese_reminder (str): Vietnamese reminder text from LLM or fallback.
            action_type (str | None): Optional action category label. Defaults to None.
            is_fallback (bool): Whether this message uses deterministic fallback text.

        Returns:
            tuple[str, discord.Embed]: Tuple of (discord_mention_content, embed).
        """
        mention_content = " ".join(target.mention_text for target in event.targets)
        embed_title = "🔔 Nhắc việc từ GitHub"
        if action_type:
            embed_title = f"🔔 Nhắc việc từ GitHub ({action_type})"

        embed = discord.Embed(
            title=embed_title,
            description=vietnamese_reminder.strip(),
            url=event.source_url,
            color=0xFFA500 if is_fallback else 0x2EA44F,
        )

        comment_preview = event.comment_body.strip()
        if len(comment_preview) > 950:
            comment_preview = comment_preview[:947] + "..."
        if comment_preview:
            embed.add_field(
                name="💬 Nội dung comment",
                value=f">>> {comment_preview}",
                inline=False,
            )

        tagged_lines = [
            f"• **{t.mapping.full_name}** (`@{t.mapping.github_username}`) → {t.mention_text}"
            for t in event.targets
        ]
        embed.add_field(
            name="👥 Thành viên được nhắc",
            value="\n".join(tagged_lines),
            inline=False,
        )

        footer_parts = [part for part in (event.title, event.author) if part]
        if footer_parts:
            footer_text = " • ".join(footer_parts)
            embed.set_footer(text=footer_text[:2048])

        return mention_content, embed

    def build_fallback_message(
        self, event: GitHubMentionEvent
    ) -> tuple[str, discord.Embed]:
        """Build a deterministic Vietnamese reminder when LLM generation fails.

        Args:
            event (GitHubMentionEvent): Parsed GitHub mention event.

        Returns:
            tuple[str, discord.Embed]: Fallback mention content and embed.
        """
        names = ", ".join(t.mapping.full_name for t in event.targets)
        reminder = (
            f"{names} ơi, bạn vừa được nhắc đến trong một hoạt động/comment mới trên GitHub. "
            "Vui lòng kiểm tra nội dung bên dưới nhé!"
        )
        return self.build_reminder_embed(
            event=event,
            vietnamese_reminder=reminder,
            is_fallback=True,
        )
