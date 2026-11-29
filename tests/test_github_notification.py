"""Unit tests for GitHub log mention parsing, mapping, skill execution, and cog routing."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.agent.context import ContextEngine
from app.agent.core import KimAgent
from app.agent.models import AgentRequest, AgentResponse, SkillContext
from app.agent.registry import SkillRegistry
from app.agent.skills.github_mention_skill import GithubMentionSkill
from app.core.config import settings
from app.presentation.github_cog import GithubLogCog
from app.services.github_notification import GithubNotificationService


def _make_member(
    member_id: int,
    name: str,
    global_name: str | None = None,
    display_name: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=member_id,
        name=name,
        global_name=global_name or name,
        display_name=display_name or name,
        bot=False,
    )


def _make_guild(members: list[SimpleNamespace]) -> SimpleNamespace:
    def get_member_named(target: str) -> SimpleNamespace | None:
        for member in members:
            if member.name == target or member.display_name == target:
                return member
        return None

    return SimpleNamespace(
        id=1513947990497431572,
        members=members,
        voice_channels=[],
        get_member_named=get_member_named,
    )


class TestGithubNotificationService(unittest.TestCase):
    """Tests for GithubNotificationService mapping, parsing, and embed formatting."""

    def setUp(self) -> None:
        self.service = GithubNotificationService()
        self.members = [
            _make_member(101, "huuannnn", display_name="Hữu An"),
            _make_member(102, "myduy0710", display_name="Nhật Duy"),
            _make_member(103, "oct28th.khoi", display_name="Thái Khôi"),
            _make_member(104, "htrnguyen04", display_name="Trọng Nguyễn"),
            _make_member(105, "chitrung46", display_name="Chí Trung"),
            _make_member(106, "kthen_cuti", display_name="Kiều Thanh"),
            _make_member(107, "whojsdat", display_name="Tiến Đạt"),
            _make_member(108, "kaizzz_303", display_name="Đăng Khoa"),
            _make_member(109, "vietngia249", display_name="Việt Nghĩa"),
        ]
        self.guild = _make_guild(self.members)

    def test_all_nine_mappings_resolve_correctly(self) -> None:
        expected = {
            "huuannnn": ("huuannnn", 101),
            "mainhatduy": ("myduy0710", 102),
            "ntkhoi2810": ("oct28th.khoi", 103),
            "htrnguyen": ("htrnguyen04", 104),
            "truni46": ("chitrung46", 105),
            "DoThanh1611": ("kthen_cuti", 106),
            "datvn21": ("whojsdat", 107),
            "ndk-303": ("kaizzz_303", 108),
            "vietngia249": ("vietngia249", 109),
        }
        mappings = self.service.get_mappings()
        self.assertEqual(len(mappings), 9)

        targets = self.service.resolve_targets(list(expected.keys()), self.guild)
        self.assertEqual(len(targets), 9)
        for target in targets:
            expected_discord, expected_id = expected[target.mapping.github_username]
            self.assertEqual(target.mapping.discord_username, expected_discord)
            self.assertEqual(target.discord_user_id, expected_id)
            self.assertEqual(target.mention_text, f"<@{expected_id}>")

    def test_extract_github_mentions_ignores_urls_emails_and_unmapped_handles(
        self,
    ) -> None:
        text = (
            "Link https://github.com/huuannnn/repo/pull/12\n"
            "Email: ndk-303@example.com and @types/node @dependabot @everyone\n"
            "Nhờ @dothanh1611 và @ndk-303 review giúp @MainhatDuy, @ndk-303 check thêm nhé!"
        )
        mentions = self.service.extract_github_mentions(text)
        self.assertEqual(mentions, ["DoThanh1611", "ndk-303", "mainhatduy"])

    def test_parse_discord_message_from_github_embed(self) -> None:
        embed = SimpleNamespace(
            title="[secretary-Kim:main] New comment on PR #42",
            author=SimpleNamespace(name="htrnguyen"),
            description="@mainhatduy @datvn21 check giúp mình cấu hình deploy CI này trước 5h chiều nhé.",
            url="https://github.com/aiai/secretary-Kim/pull/42#issuecomment-1",
            fields=[],
        )
        message = SimpleNamespace(
            id=999,
            content="",
            embeds=[embed],
            guild=self.guild,
        )

        event = self.service.parse_discord_message(message)
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.mentioned_github_users, ["mainhatduy", "datvn21"])
        self.assertEqual([t.mention_text for t in event.targets], ["<@102>", "<@107>"])
        self.assertEqual(
            event.source_url,
            "https://github.com/aiai/secretary-Kim/pull/42#issuecomment-1",
        )
        self.assertIn("@mainhatduy", event.comment_body)

    def test_resolve_discord_member_fallback_when_missing_from_guild(self) -> None:
        empty_guild = _make_guild([])
        targets = self.service.resolve_targets(["truni46"], empty_guild)
        self.assertEqual(len(targets), 1)
        self.assertIsNone(targets[0].discord_user_id)
        self.assertEqual(targets[0].mention_text, "@chitrung46")


class TestGithubMentionSkillAndAgent(unittest.IsolatedAsyncioTestCase):
    """Tests for GithubMentionSkill execution and KimAgent tool routing."""

    async def test_skill_formats_discord_mentions_and_vietnamese_embed(self) -> None:
        service = GithubNotificationService()
        skill = GithubMentionSkill(service)
        guild = _make_guild([_make_member(102, "myduy0710", display_name="Nhật Duy")])
        message = SimpleNamespace(
            content="@mainhatduy kiểm tra lại phần config Firebase giúp mình nhé.",
            embeds=[],
            guild=guild,
        )
        event = service.parse_discord_message(message)
        assert event is not None

        context = SkillContext(
            guild_id="1513947990497431572",
            channel_id="1515265681489264710",
            user_id="1",
            user_name="GitHub",
            metadata={"github_event": event},
        )
        result = await skill.execute(
            "send_github_mention_reminder",
            {
                "vietnamese_reminder": "Nhật Duy ơi, bạn được nhắc kiểm tra lại phần cấu hình Firebase nhé.",
                "action_type": "Kiểm tra",
            },
            context,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.message, "<@102>")
        self.assertIsNotNone(result.embed)
        self.assertIn("Kiểm tra", result.embed.title)
        self.assertIn("cấu hình Firebase", result.embed.description)

    async def test_kim_agent_forces_github_mention_tool_when_configured(self) -> None:
        service = GithubNotificationService()
        registry = SkillRegistry()
        registry.register(GithubMentionSkill(service))
        with patch.object(settings, "GEMINI_API_KEY", "test-api-key"):
            agent = KimAgent(skill_registry=registry, context_engine=ContextEngine())

        guild = _make_guild([_make_member(101, "huuannnn")])
        event = service.parse_discord_message(
            SimpleNamespace(
                content="@huuannnn nhờ bạn review prompt mới.",
                embeds=[],
                guild=guild,
            )
        )
        assert event is not None

        mock_call = SimpleNamespace(
            name="send_github_mention_reminder",
            args={
                "vietnamese_reminder": "Hữu An ơi, có yêu cầu review prompt mới trên GitHub nè.",
                "action_type": "Review PR",
            },
        )
        mock_response = SimpleNamespace(function_calls=[mock_call], text=None)
        mock_generate = AsyncMock(return_value=mock_response)
        agent.client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=mock_generate))
        )

        req = AgentRequest(
            user_id="1",
            user_name="GitHub",
            guild_id="1513947990497431572",
            channel_id="1515265681489264710",
            content=service.build_agent_prompt(event),
            discord_guild=guild,
            forced_function_name="send_github_mention_reminder",
            metadata={"github_event": event},
        )
        resp = await agent.process(req)

        self.assertEqual(resp.skill_used, "send_github_mention_reminder")
        self.assertEqual(resp.content, "<@101>")
        self.assertIsNotNone(resp.embed)
        call_kwargs = mock_generate.call_args.kwargs
        self.assertEqual(
            call_kwargs[
                "config"
            ].tool_config.function_calling_config.allowed_function_names,
            ["send_github_mention_reminder"],
        )


class TestGithubLogCog(unittest.IsolatedAsyncioTestCase):
    """Tests for GithubLogCog event filtering, agent invocation, and fallback."""

    def setUp(self) -> None:
        self.service = GithubNotificationService()
        self.guild = _make_guild([_make_member(109, "vietngia249")])
        self.bot = SimpleNamespace(
            user=SimpleNamespace(id=999999),
            github_notification_service=self.service,
            kim_agent=SimpleNamespace(process=AsyncMock()),
            get_channel=MagicMock(return_value=None),
            fetch_channel=AsyncMock(return_value=None),
        )
        self.cog = GithubLogCog(self.bot)

    async def test_ignores_messages_outside_github_log_channel(self) -> None:
        message = SimpleNamespace(
            id=1,
            author=SimpleNamespace(id=2, display_name="GitHub"),
            channel=SimpleNamespace(id=12345),
            content="@vietngia249 check this",
            embeds=[],
            guild=self.guild,
            reply=AsyncMock(),
        )
        with patch.object(settings, "GITHUB_LOG_CHANNEL_ID", 1515265681489264710):
            await self.cog.on_message(message)

        self.bot.kim_agent.process.assert_not_called()
        message.reply.assert_not_called()

    async def test_replies_with_llm_reminder_when_mapped_user_mentioned(self) -> None:
        embed = SimpleNamespace(
            title="[repo] Comment on #10",
            author=SimpleNamespace(name="huuannnn"),
            description="@vietngia249 sửa lại API response giúp mình nhé.",
            url="https://github.com/org/repo/issues/10",
            fields=[],
        )
        message = SimpleNamespace(
            id=2,
            author=SimpleNamespace(id=2, display_name="GitHub"),
            channel=SimpleNamespace(id=1515265681489264710),
            content="",
            embeds=[embed],
            guild=self.guild,
            reply=AsyncMock(),
        )
        self.bot.kim_agent.process.return_value = AgentResponse(
            content="<@109>",
            embed=MagicMock(),
            skill_used="send_github_mention_reminder",
        )

        with (
            patch.object(settings, "GITHUB_LOG_CHANNEL_ID", 1515265681489264710),
            patch.object(settings, "GITHUB_NOTIFY_CHANNEL_ID", 0),
        ):
            await self.cog.on_message(message)

        self.bot.kim_agent.process.assert_awaited_once()
        message.reply.assert_awaited_once()
        reply_kwargs = message.reply.call_args.kwargs
        self.assertEqual(reply_kwargs["content"], "<@109>")
        self.assertFalse(reply_kwargs["mention_author"])

    async def test_uses_fallback_embed_when_agent_does_not_call_skill(self) -> None:
        message = SimpleNamespace(
            id=3,
            author=SimpleNamespace(id=2, display_name="GitHub"),
            channel=SimpleNamespace(id=1515265681489264710),
            content="@vietngia249 cần check gấp lỗi build.",
            embeds=[],
            guild=self.guild,
            reply=AsyncMock(),
        )
        self.bot.kim_agent.process.return_value = AgentResponse(
            content="Error",
            embed=None,
            skill_used=None,
        )

        with (
            patch.object(settings, "GITHUB_LOG_CHANNEL_ID", 1515265681489264710),
            patch.object(settings, "GITHUB_NOTIFY_CHANNEL_ID", 0),
        ):
            await self.cog.on_message(message)

        message.reply.assert_awaited_once()
        reply_kwargs = message.reply.call_args.kwargs
        self.assertEqual(reply_kwargs["content"], "<@109>")
        self.assertIn("Việt Nghĩa", reply_kwargs["embed"].description)


class TestContainerWiring(unittest.TestCase):
    """Tests for DI container wiring of GitHub notification components."""

    def test_container_wires_github_service_skill_and_bot(self) -> None:
        from app.core.container import Container

        with patch.object(settings, "GEMINI_API_KEY", "test-api-key"):
            container = Container()
            registry = container.skill_registry()
            registry.register(container.github_mention_skill())
            bot = container.discord_bot()

            self.assertIsNotNone(bot.github_notification_service)
            self.assertIn(
                "send_github_mention_reminder",
                [d.name for d in registry.get_all_function_declarations()],
            )
