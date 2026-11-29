"""Domain models for GitHub-to-Discord mention notifications."""

from pydantic import BaseModel, Field


class GitHubUserMapping(BaseModel):
    """Mapping between a team member's GitHub account and Discord identity."""

    full_name: str = Field(description="Team member display name")
    role: str = Field(description="Team member role")
    github_username: str = Field(description="GitHub handle without leading @")
    discord_username: str = Field(description="Discord handle without leading @")
    discord_user_id: int | None = Field(
        None, description="Optional explicit numeric Discord user ID override"
    )


class ResolvedMentionTarget(BaseModel):
    """Resolved Discord mention target derived from a GitHub mention."""

    mapping: GitHubUserMapping = Field(description="Matched GitHub-to-Discord mapping")
    discord_user_id: int | None = Field(
        None, description="Resolved numeric Discord member ID if found in guild"
    )
    mention_text: str = Field(
        description="Discord mention string (<@id> when resolved, otherwise @username)"
    )


class GitHubMentionEvent(BaseModel):
    """Parsed GitHub log event containing at least one mapped @mention."""

    title: str = Field("", description="Event or embed title from the GitHub log")
    author: str | None = Field(
        None, description="GitHub author or actor extracted from the log"
    )
    comment_body: str = Field(
        description="Extracted comment or message segment containing the mention"
    )
    source_url: str | None = Field(
        None, description="Direct URL to the GitHub issue, PR, or comment if present"
    )
    raw_text: str = Field(
        description="Combined normalized text from message content and embeds"
    )
    mentioned_github_users: list[str] = Field(
        default_factory=list,
        description="Ordered list of matched canonical GitHub usernames",
    )
    targets: list[ResolvedMentionTarget] = Field(
        default_factory=list,
        description="Ordered list of resolved Discord mention targets",
    )
