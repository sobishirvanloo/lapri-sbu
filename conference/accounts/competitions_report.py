"""Unified competition participants report and CSV/PDF export builders."""
from django.db.models import Count, Q
from django.urls import reverse

from accounts.templatetags.fa import fa_digits, jdate
from content.models import YaldaSection
from content.yalda_models import OptoMazeAttempt, OptoMazeScore, YaldaEntry, YaldaSignup

COMPETITION_TABS = (
    ("all", "همهٔ مسابقات"),
    ("golden", "فوتون طلایی"),
    ("yalda", "فوتون یلدایی"),
    ("chess", "هزارتوی اپتوژنتیک"),
)
VALID_COMPETITIONS = frozenset(key for key, _ in COMPETITION_TABS)

SORT_MODES = (
    ("votes_first", "بیشترین آرا، سپس بیشترین امتیاز"),
    ("score_first", "بیشترین امتیاز، سپس بیشترین آرا"),
)
VALID_SORT_MODES = frozenset(key for key, _ in SORT_MODES)

BADGE_LABELS = {
    "flawless": "بدون خطا (+۱۵٪)",
    "sniper": "تک‌تیرانداز فوتونی (+۱۰٪)",
    "risk_taker": "ریسک‌پذیر",
}

DEFAULT_TITLES = {
    "golden": "جایزه فوتون طلایی",
    "yalda": "جایزه فوتون یلدایی",
    "chess": "هزارتوی اپتوژنتیک",
}


def _user_base_info(user, fallback_name=""):
    raw_full = user.get_full_name().strip()
    full_name = raw_full or (fallback_name or "").strip() or "—"
    role_label = "استاد و داور" if user.is_reviewer else user.get_role_display()
    account_status = "فعال" if user.is_active else "مسدود / غیرفعال"
    if user.is_support_banned:
        account_status = f"{account_status} · مسدود پشتیبانی"
    return {
        "user": user,
        "user_id": user.pk,
        "full_name": full_name,
        "username": user.username,
        "role_label": role_label,
        "email": user.email or "",
        "phone": user.phone or "",
        "institution": user.institution or "",
        "bio": user.bio or "",
        "is_active": user.is_active,
        "account_status": account_status,
        "date_joined_fa": jdate(user.date_joined, "%Y/%m/%d"),
        "user_edit_url": reverse("student_admin:accounts_user_change", args=[user.pk])
        if user.is_student
        else (
            reverse("student_admin:professor_detail", args=[user.pk])
            if user.role in user.PROFESSOR_ROLES
            else ""
        ),
    }


def _photo_rows(sections_by_key):
    entries = list(
        YaldaEntry.objects.select_related("user", "section")
        .filter(section__key__in=("golden", "yalda"))
        .annotate(vote_count=Count("votes"))
    )
    grouped = {"golden": [], "yalda": []}
    for entry in entries:
        key = entry.section.key
        sec = sections_by_key.get(key) or entry.section
        user_info = _user_base_info(entry.user)
        votes = int(entry.vote_count or 0)
        created_ts = entry.created_at.timestamp() if entry.created_at else 0.0
        comp_title = DEFAULT_TITLES.get(key, sec.title)
        gallery_url = ""
        if sec.is_published and entry.is_visible and entry.moderation_status == YaldaEntry.Moderation.APPROVED:
            gallery_url = reverse("content:yalda_work", args=[key, entry.pk])

        searchable_parts = [
            comp_title,
            user_info["full_name"],
            user_info["username"],
            user_info["email"],
            user_info["phone"],
            user_info["institution"],
            user_info["bio"],
            user_info["role_label"],
            entry.title,
            entry.author_name,
            entry.organization,
            entry.description,
            entry.answer_summary,
        ]
        grouped[key].append(
            {
                **user_info,
                "row_key": f"{key}:{entry.pk}",
                "competition_key": key,
                "competition_label": comp_title,
                "kind": "photo",
                "section_rank": 0,
                "votes": votes,
                "score": 0,
                "max_level": 0,
                "best_time_ms": 0,
                "best_time_sort": 10**9,
                "best_time_display": "",
                "total_errors": 0,
                "official_attempts": 0,
                "total_attempts": 0,
                "badges_text": "",
                "level_scores_text": "",
                "work_title": entry.title,
                "author_name": entry.author_name,
                "work_organization": entry.organization,
                "work_description": entry.description,
                "signup_name": "",
                "signup_university": "",
                "signup_contact": "",
                "signup_level": "",
                "answers_text": entry.answer_summary,
                "status_label": (
                    "در انتظار تأیید ادمین" if entry.moderation_status == YaldaEntry.Moderation.PENDING else
                    "تأیید نشد" if entry.moderation_status == YaldaEntry.Moderation.REJECTED else
                    "منتشر در گالری" if entry.is_visible else "مخفی در گالری"
                ),
                "gallery_url": gallery_url,
                "submitted_at_fa": jdate(entry.created_at, "%Y/%m/%d %H:%M"),
                "sort_ts": created_ts,
                "tie_id": str(entry.pk),
                "searchable": " ".join(p for p in searchable_parts if p).casefold(),
            }
        )

    for key in ("golden", "yalda"):
        grouped[key].sort(key=lambda r: (-r["votes"], -r["sort_ts"], r["tie_id"]))
        for idx, row in enumerate(grouped[key], 1):
            row["section_rank"] = idx

    return grouped["golden"], grouped["yalda"]


def _chess_rows(sections_by_key):
    scores_by_uid = {
        rec.user_id: rec
        for rec in OptoMazeScore.objects.select_related("user").all()
    }
    signups_by_uid = {
        rec.user_id: rec
        for rec in YaldaSignup.objects.select_related("user").all()
    }
    attempts_by_uid = {
        row["user_id"]: row
        for row in OptoMazeAttempt.objects.values("user_id").annotate(
            total=Count("id"),
            official=Count("id", filter=Q(is_official=True)),
        )
    }

    all_uids = sorted(set(scores_by_uid) | set(signups_by_uid))
    sec = sections_by_key.get("chess")
    comp_title = DEFAULT_TITLES["chess"]
    rows = []
    for uid in all_uids:
        score_rec = scores_by_uid.get(uid)
        signup = signups_by_uid.get(uid)
        user = score_rec.user if score_rec else signup.user
        att_info = attempts_by_uid.get(uid, {})

        signup_name = signup.name if signup else ""
        signup_univ = signup.university if signup else ""
        signup_contact = signup.contact if signup else ""
        signup_level = signup.get_level_display() if signup else ""
        signup_answers = signup.answer_summary if signup else ""

        user_info = _user_base_info(user, fallback_name=signup_name)
        if not user_info["institution"] and signup_univ:
            user_info["institution"] = signup_univ

        total_score = int(score_rec.total_score) if score_rec else 0
        max_level = int(score_rec.max_level) if score_rec else 0
        best_time_ms = int(score_rec.best_time_ms) if score_rec else 0
        best_time_sort = best_time_ms if best_time_ms > 0 else 10**9
        best_time_display = f"{round(best_time_ms / 1000.0, 2)} ثانیه" if best_time_ms > 0 else ""
        total_errors = int(score_rec.total_errors) if score_rec else 0
        badges_list = [BADGE_LABELS.get(b, str(b)) for b in (score_rec.badges or [])] if score_rec else []
        badges_text = "، ".join(badges_list)

        lvl_pairs = []
        if score_rec and isinstance(score_rec.level_scores, dict):
            for k, v in score_rec.level_scores.items():
                if str(k).isdigit():
                    lvl_pairs.append((int(k), int(v or 0)))
        lvl_pairs.sort()
        level_scores_text = " · ".join(f"م{lvl}:{pts}" for lvl, pts in lvl_pairs)

        activity_dt = None
        if score_rec and signup:
            activity_dt = max(score_rec.updated_at, signup.created_at)
        elif score_rec:
            activity_dt = score_rec.updated_at
        elif signup:
            activity_dt = signup.created_at
        sort_ts = activity_dt.timestamp() if activity_dt else 0.0

        if score_rec and signup:
            status_label = "ثبت‌نام + بازی"
        elif score_rec:
            status_label = "ثبت امتیاز بازی"
        else:
            status_label = "فقط ثبت‌نام"

        searchable_parts = [
            comp_title,
            user_info["full_name"],
            user_info["username"],
            user_info["email"],
            user_info["phone"],
            user_info["institution"],
            user_info["bio"],
            user_info["role_label"],
            signup_name,
            signup_univ,
            signup_contact,
            signup_level,
            signup_answers,
            badges_text,
        ]
        rows.append(
            {
                **user_info,
                "row_key": f"chess:{uid}",
                "competition_key": "chess",
                "competition_label": comp_title,
                "kind": "game",
                "section_rank": 0,
                "votes": 0,
                "score": total_score,
                "max_level": max_level,
                "best_time_ms": best_time_ms,
                "best_time_sort": best_time_sort,
                "best_time_display": best_time_display,
                "total_errors": total_errors,
                "official_attempts": int(att_info.get("official", 0)),
                "total_attempts": int(att_info.get("total", 0)),
                "badges_text": badges_text,
                "level_scores_text": level_scores_text,
                "work_title": f"مرحله {max_level}/۱۰" if max_level or total_score else (signup_level or "ثبت‌نام‌شده"),
                "work_organization": signup_univ,
                "work_description": "",
                "signup_name": signup_name,
                "signup_university": signup_univ,
                "signup_contact": signup_contact,
                "signup_level": signup_level,
                "answers_text": signup_answers,
                "status_label": status_label,
                "gallery_url": reverse("content:yalda_chess_standings") if sec and sec.is_published else "",
                "submitted_at_fa": jdate(activity_dt, "%Y/%m/%d %H:%M") if activity_dt else "—",
                "sort_ts": sort_ts,
                "tie_id": str(uid),
                "searchable": " ".join(p for p in searchable_parts if p).casefold(),
            }
        )

    rows.sort(
        key=lambda r: (
            -r["score"],
            -r["max_level"],
            r["best_time_sort"],
            -r["sort_ts"],
            r["user_id"],
        )
    )
    for idx, row in enumerate(rows, 1):
        row["section_rank"] = idx
    return rows


def build_competitions_report(competition="all", query="", sort_mode="votes_first"):
    comp = competition if competition in VALID_COMPETITIONS else "all"
    s_mode = sort_mode if sort_mode in VALID_SORT_MODES else "votes_first"
    clean_query = (query or "").replace("\x00", "").strip()[:150]

    sections_by_key = {
        sec.key: sec
        for sec in YaldaSection.objects.filter(key__in=("golden", "yalda", "chess"))
    }
    golden_rows, yalda_rows = _photo_rows(sections_by_key)
    chess_rows = _chess_rows(sections_by_key)
    all_rows = golden_rows + yalda_rows + chess_rows

    if s_mode == "score_first":
        all_rows.sort(
            key=lambda r: (
                -r["score"],
                -r["votes"],
                -r["max_level"],
                r["best_time_sort"],
                -r["sort_ts"],
                r["user_id"],
            )
        )
    else:
        all_rows.sort(
            key=lambda r: (
                -r["votes"],
                -r["score"],
                -r["max_level"],
                r["best_time_sort"],
                -r["sort_ts"],
                r["user_id"],
            )
        )

    pool = {
        "all": all_rows,
        "golden": golden_rows,
        "yalda": yalda_rows,
        "chess": chess_rows,
    }[comp]

    terms = [t.casefold() for t in clean_query.split() if t]
    if terms:
        filtered = [r for r in pool if all(term in r["searchable"] for term in terms)]
    else:
        filtered = list(pool)

    unique_users = {r["user_id"] for r in all_rows}
    counts = {
        "all": len(all_rows),
        "unique_users": len(unique_users),
        "golden": len(golden_rows),
        "yalda": len(yalda_rows),
        "chess": len(chess_rows),
        "filtered": len(filtered),
        "golden_votes": sum(r["votes"] for r in golden_rows),
        "yalda_votes": sum(r["votes"] for r in yalda_rows),
        "chess_players": sum(1 for r in chess_rows if r["score"] > 0 or r["max_level"] > 0),
    }

    return {
        "competition": comp,
        "sort_mode": s_mode,
        "query": clean_query,
        "rows": filtered,
        "counts": counts,
    }


def _photo_title_with_credit(row):
    if row["author_name"]:
        return f"عکاس: {row['author_name']} · {row['work_title']}"
    return row["work_title"]


def _photo_detail_line(row):
    parts = [_photo_title_with_credit(row)]
    if row["work_organization"]:
        parts.append(row["work_organization"])
    parts.append(row["status_label"])
    return " · ".join(p for p in parts if p)


def _chess_detail_line(row):
    parts = [f"مرحله {fa_digits(row['max_level'])} از ۱۰"]
    if row["best_time_ms"] > 0:
        parts.append(f"{fa_digits(round(row['best_time_ms'] / 1000.0, 1))}ث")
    if row["total_errors"]:
        parts.append(f"{fa_digits(row['total_errors'])} خطا")
    if row["signup_level"]:
        parts.append(row["signup_level"])
    return " · ".join(parts)


def build_competition_export(report, export_fmt):
    """Return ``(filename, headers, rows, title, col_weights)`` for CSV or PDF."""
    comp = report["competition"]
    data_rows = report["rows"]
    file_map = {
        "all": "competitions-all",
        "golden": "competition-golden-photon",
        "yalda": "competition-yalda-photon",
        "chess": "competition-opto-maze",
    }
    title_map = {
        "all": "فهرست کامل شرکت‌کنندگان هر سه مسابقه",
        "golden": "شرکت‌کنندگان جایزه فوتون طلایی (بر اساس بیشترین آرا)",
        "yalda": "شرکت‌کنندگان جایزه فوتون یلدایی (بر اساس بیشترین آرا)",
        "chess": "شرکت‌کنندگان هزارتوی اپتوژنتیک (بر اساس بیشترین امتیاز)",
    }
    base_name = file_map[comp]
    title = title_map[comp]

    if export_fmt == "csv":
        if comp in ("golden", "yalda"):
            headers = [
                "رتبه",
                "مسابقه",
                "نام و نام خانوادگی",
                "نام کاربری",
                "ایمیل",
                "شماره تلفن",
                "دانشگاه یا مؤسسه",
                "نقش",
                "درباره من",
                "وضعیت حساب",
                "تاریخ عضویت",
                "تعداد آرا",
                "عنوان اثر",
                "دانشگاه یا تیم اثر",
                "توضیح اثر",
                "پاسخ‌های فرم مسابقه",
                "وضعیت در گالری",
                "زمان ثبت اثر",
                "نام عکاس",
            ]
            rows = [
                [
                    r["section_rank"],
                    r["competition_label"],
                    r["full_name"],
                    r["username"],
                    r["email"],
                    r["phone"],
                    r["institution"],
                    r["role_label"],
                    r["bio"],
                    r["account_status"],
                    r["date_joined_fa"],
                    r["votes"],
                    r["work_title"],
                    r["work_organization"],
                    r["work_description"],
                    r["answers_text"],
                    r["status_label"],
                    r["submitted_at_fa"],
                    r["author_name"] or r["full_name"],
                ]
                for r in data_rows
            ]
            return f"{base_name}.csv", headers, rows, title, None

        if comp == "chess":
            headers = [
                "رتبه",
                "مسابقه",
                "نام و نام خانوادگی",
                "نام کاربری",
                "ایمیل",
                "شماره تلفن",
                "دانشگاه یا مؤسسه",
                "نقش",
                "درباره من",
                "وضعیت حساب",
                "تاریخ عضویت",
                "امتیاز کل",
                "بالاترین مرحله",
                "بهترین زمان (ms)",
                "خطاهای رسمی",
                "تعداد تلاش‌های رسمی",
                "نشان‌های افتخار",
                "امتیاز مراحل",
                "نام فرم ثبت‌نام",
                "دانشگاه ثبت‌نام",
                "تماس ثبت‌نام",
                "سطح ثبت‌نام",
                "پاسخ‌های فرم ثبت‌نام",
                "وضعیت",
                "آخرین زمان فعالیت",
            ]
            rows = [
                [
                    r["section_rank"],
                    r["competition_label"],
                    r["full_name"],
                    r["username"],
                    r["email"],
                    r["phone"],
                    r["institution"],
                    r["role_label"],
                    r["bio"],
                    r["account_status"],
                    r["date_joined_fa"],
                    r["score"],
                    r["max_level"],
                    r["best_time_ms"],
                    r["total_errors"],
                    r["official_attempts"],
                    r["badges_text"],
                    r["level_scores_text"],
                    r["signup_name"],
                    r["signup_university"],
                    r["signup_contact"],
                    r["signup_level"],
                    r["answers_text"],
                    r["status_label"],
                    r["submitted_at_fa"],
                ]
                for r in data_rows
            ]
            return f"{base_name}.csv", headers, rows, title, None

        headers = [
            "ردیف",
            "مسابقه",
            "رتبه در مسابقه",
            "نام و نام خانوادگی",
            "نام کاربری",
            "ایمیل",
            "شماره تلفن",
            "دانشگاه یا مؤسسه",
            "نقش",
            "درباره من",
            "وضعیت حساب",
            "تاریخ عضویت",
            "تعداد آرا",
            "امتیاز کل",
            "عنوان اثر / مرحله",
            "توضیحات / دانشگاه ثبت‌نام",
            "تماس ثبت‌نام / پاسخ‌ها",
            "وضعیت",
            "زمان ثبت",
            "نام عکاس",
        ]
        rows = [
            [
                idx,
                r["competition_label"],
                r["section_rank"],
                r["full_name"],
                r["username"],
                r["email"],
                r["phone"],
                r["institution"],
                r["role_label"],
                r["bio"],
                r["account_status"],
                r["date_joined_fa"],
                r["votes"] if r["kind"] == "photo" else "",
                r["score"] if r["kind"] == "game" else "",
                r["work_title"],
                r["work_description"] or r["work_organization"] or r["level_scores_text"],
                " | ".join(p for p in (r["signup_contact"], r["badges_text"], r["answers_text"]) if p),
                r["status_label"],
                r["submitted_at_fa"],
                (r["author_name"] or r["full_name"]) if r["kind"] == "photo" else "",
            ]
            for idx, r in enumerate(data_rows, 1)
        ]
        return f"{base_name}.csv", headers, rows, title, None

    # PDF layout (landscape A4 @ 150 DPI, proportional columns so full info remains readable)
    if comp in ("golden", "yalda"):
        headers = [
            "رتبه",
            "نام و نام خانوادگی",
            "نام کاربری",
            "ایمیل",
            "تلفن",
            "دانشگاه / مؤسسه",
            "نقش",
            "آرا",
            "اثر / عکاس",
            "وضعیت و تاریخ",
        ]
        col_weights = [0.55, 1.5, 1.15, 1.65, 1.05, 1.45, 0.85, 0.6, 1.55, 1.15]
        rows = [
            [
                fa_digits(r["section_rank"]),
                r["full_name"],
                r["username"],
                r["email"],
                r["phone"],
                r["institution"] or r["work_organization"],
                r["role_label"],
                fa_digits(r["votes"]),
                _photo_title_with_credit(r),
                f"{r['status_label']} · {fa_digits(r['submitted_at_fa'])}",
            ]
            for r in data_rows
        ]
        return f"{base_name}.pdf", headers, rows, title, col_weights

    if comp == "chess":
        headers = [
            "رتبه",
            "نام و نام خانوادگی",
            "نام کاربری",
            "ایمیل",
            "تلفن",
            "دانشگاه / مؤسسه",
            "امتیاز",
            "مرحله و زمان",
            "نشان‌ها / ثبت‌نام",
            "آخرین فعالیت",
        ]
        col_weights = [0.55, 1.5, 1.15, 1.65, 1.05, 1.45, 0.85, 1.2, 1.4, 1.1]
        rows = [
            [
                fa_digits(r["section_rank"]),
                r["full_name"],
                r["username"],
                r["email"],
                r["phone"] or r["signup_contact"],
                r["institution"],
                fa_digits(r["score"]),
                _chess_detail_line(r),
                r["badges_text"] or r["status_label"],
                fa_digits(r["submitted_at_fa"]),
            ]
            for r in data_rows
        ]
        return f"{base_name}.pdf", headers, rows, title, col_weights

    headers = [
        "#",
        "مسابقه",
        "نام و نام خانوادگی",
        "نام کاربری",
        "ایمیل",
        "تلفن",
        "دانشگاه / مؤسسه",
        "آرا",
        "امتیاز",
        "جزئیات و تاریخ",
    ]
    col_weights = [0.5, 1.25, 1.45, 1.1, 1.55, 1.0, 1.35, 0.55, 0.75, 1.75]
    rows = [
        [
            fa_digits(idx),
            f"{r['competition_label']} (#{fa_digits(r['section_rank'])})",
            r["full_name"],
            r["username"],
            r["email"],
            r["phone"] or r["signup_contact"],
            r["institution"],
            fa_digits(r["votes"]) if r["kind"] == "photo" else "—",
            fa_digits(r["score"]) if r["kind"] == "game" else "—",
            (_photo_detail_line(r) if r["kind"] == "photo" else _chess_detail_line(r)),
        ]
        for idx, r in enumerate(data_rows, 1)
    ]
    return f"{base_name}.pdf", headers, rows, title, col_weights
