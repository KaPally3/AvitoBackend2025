from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey,
    DateTime,
    UniqueConstraint,
    Index,
    CheckConstraint,
)
from sqlalchemy.orm import relationship

from .db import Base


class Team(Base):
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, unique=True, index=True)

    users = relationship("User", back_populates="team")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    user_id = Column(String, nullable=False, unique=True, index=True)
    username = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    team_id = Column(
        Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )

    team = relationship("Team", back_populates="users")

    authored_prs = relationship(
        "PullRequest",
        back_populates="author",
        cascade="all, delete-orphan",
        foreign_keys="PullRequest.author_id",
    )
    review_assignments = relationship(
        "PullRequestReviewer",
        back_populates="reviewer",
        cascade="all, delete-orphan",
    )

    __table_args__ = (Index("ix_users_team_id_is_active", "team_id", "is_active"),)


class PullRequest(Base):
    __tablename__ = "pull_requests"

    id = Column(Integer, primary_key=True)
    pr_id = Column(String, nullable=False, unique=True, index=True)
    name = Column(String, nullable=False)

    author_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    author = relationship(
        "User", back_populates="authored_prs", foreign_keys=[author_id]
    )

    status = Column(String, nullable=False, default="OPEN")
    created_at = Column(DateTime(timezone=True), nullable=True)
    merged_at = Column(DateTime(timezone=True), nullable=True)

    reviewers = relationship(
        "PullRequestReviewer",
        back_populates="pull_request",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'MERGED')", name="ck_pr_status"),
    )


class PullRequestReviewer(Base):
    __tablename__ = "pull_request_reviewers"

    id = Column(Integer, primary_key=True)
    pr_id = Column(
        Integer, ForeignKey("pull_requests.id", ondelete="CASCADE"), nullable=False
    )
    reviewer_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    pull_request = relationship("PullRequest", back_populates="reviewers")
    reviewer = relationship("User", back_populates="review_assignments")

    __table_args__ = (
        UniqueConstraint("pr_id", "reviewer_id", name="uq_pr_reviewer"),
        Index("ix_pr_reviewers_reviewer_id", "reviewer_id"),
    )
