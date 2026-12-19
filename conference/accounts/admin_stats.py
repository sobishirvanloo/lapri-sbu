"""Lightweight live summary counters for the three role-based admin hubs."""
from django.db.models import Count, Q


def reviewer_hub_stats():
    from accounts.models import User
    from content.models import ReviewerBankEntry
    from reviews.models import Assignment, Criterion, Paper, Review, ReviewSection

    papers = Paper.objects.aggregate(
        total=Count("pk"),
        oral=Count("pk", filter=Q(kind="oral")),
        poster=Count("pk", filter=Q(kind="poster")),
    )
    reviews = Review.objects.aggregate(
        total=Count("pk"),
        final=Count("pk", filter=Q(status="final")),
        draft=Count("pk", filter=Q(status="draft")),
    )
    sections = ReviewSection.objects.aggregate(
        total=Count("pk"),
        open=Count("pk", filter=Q(is_open=True)),
        closed=Count("pk", filter=Q(is_open=False)),
    )
    return {
        "papers_total": papers["total"],
        "papers_oral": papers["oral"],
        "papers_poster": papers["poster"],
        "assignments_total": Assignment.objects.count(),
        "reviews_total": reviews["total"],
        "reviews_final": reviews["final"],
        "reviews_draft": reviews["draft"],
        "sections_total": sections["total"],
        "sections_open": sections["open"],
        "sections_closed": sections["closed"],
        "criteria_total": Criterion.objects.count(),
        "reviewers_total": User.objects.filter(role=User.Roles.REVIEWER, is_staff=False).count(),
        "professors_total": User.objects.filter(role__in=User.PROFESSOR_ROLES, is_staff=False).count(),
        "bank_entries_total": ReviewerBankEntry.objects.count(),
    }


def creator_hub_stats(user=None):
    from accounts.models import PhotoReviewNotification, User
    from content.models import (
        DayProgramItem,
        ImportantDate,
        Page,
        ProgramBlock,
        ReviewerBankField,
        ScientificCommitteeMember,
        SiteFile,
        SitePopup,
        TextGroup,
        Topic,
        YaldaEntry,
        YaldaField,
        YaldaSection,
    )
    from content.yalda_models import OptoMazeScore

    pages = Page.objects.aggregate(
        total=Count("pk"),
        published=Count("pk", filter=Q(is_published=True)),
    )
    popups = SitePopup.objects.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(is_active=True)),
    )
    entries = YaldaEntry.objects.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(moderation_status=YaldaEntry.Moderation.PENDING)),
    )
    unread_notices = 0
    if user and getattr(user, "is_authenticated", False):
        unread_notices = PhotoReviewNotification.objects.filter(
            recipient=user, read_at__isnull=True
        ).count()
    avatar_pending = User.objects.exclude(pending_avatar="").count()
    return {
        "avatar_pending": avatar_pending,
        "contest_pending": entries["pending"],
        "moderation_total": avatar_pending + entries["pending"],
        "unread_photo_notices": unread_notices,
        "popups_total": popups["total"],
        "popups_active": popups["active"],
        "page_count": pages["total"],
        "published_page_count": pages["published"],
        "topic_count": Topic.objects.count(),
        "date_count": ImportantDate.objects.count(),
        "file_count": SiteFile.objects.count(),
        "text_group_count": TextGroup.objects.count(),
        "program_block_count": ProgramBlock.objects.count(),
        "day_item_count": DayProgramItem.objects.count(),
        "committee_count": ScientificCommitteeMember.objects.count(),
        "yalda_section_count": YaldaSection.objects.count(),
        "yalda_entry_count": entries["total"],
        "yalda_field_count": YaldaField.objects.count(),
        "bank_field_count": ReviewerBankField.objects.count(),
        "maze_players_count": OptoMazeScore.objects.count(),
    }
