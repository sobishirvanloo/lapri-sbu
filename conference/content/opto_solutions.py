"""Super-admin-only verified schematic walkthroughs for Opto-Mouse Maze Pro."""
import json
import math
from functools import lru_cache
from pathlib import Path

from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache

ROWS = 10
COLS = 16
CELL_PX = 40

KIND_LABELS = {
    'mirror': 'آینه دقیق',
    'prism': 'منشور (n=1.5)',
    'nd_03': 'فیلتر ND 0.3',
    'nd_05': 'فیلتر ND 0.5',
    'nd_10': 'فیلتر ND 1.0',
    'polarizer': 'قطبش‌گر خطی',
    'splitter': 'تقسیم‌کننده ۵۰/۵۰',
    'dichroic': 'آینه دیکروئیک',
    'lens': 'عدسی (f=4 M6)',
}

KIND_SHORT = {
    'mirror': 'M',
    'prism': 'P',
    'nd_03': '0.3',
    'nd_05': '0.5',
    'nd_10': '1.0',
    'polarizer': 'θ°',
    'splitter': '50/50',
    'dichroic': 'D',
    'lens': 'f=4',
}

# Verified canonical optical layouts + step-by-step physics & walk paths for all 10 stages
STAGE_SOLUTIONS = {
    1: {
        'concept': 'کنترل رفلکس، زمان‌بندی پالس نوری و شناخت شبکه میز M6',
        'summary': 'بدون المان اپتیکی؛ برای دور زدن لیزر ثابت مرکزی (۳.۵، ۴.۵) کافی است از سطر ۵ عبور کنید و پشت سر هم از دو لیزر پالسی (x=7.5 و x=11.5) در بازه خاموشی رد شوید.',
        'optics': [],
        'safe_path': [
            (1, 1), (1, 3), (5, 3), (5, 5), (14, 5), (14, 8),
        ],
        'risk_path': [],
        'steps': [
            'از نقطه شروع (۱، ۱) مستقیماً به پایین تا خانه (۱، ۳) و سپس راست به (۵، ۳) ← (۵، ۵) حرکت کنید تا بالای لیزر ثابت (۳.۵، ۴.۵) بمانید.',
            'در سطر ۵ ابتدا ریتم لیزر پالسی عمودی ستون ۷ (دوره ۲.۲ ثانیه) را رصد کرده و بلافاصله بعد از خاموش شدن عبور کنید.',
            'در ادامه سطر ۵ منتظر پنجره خاموشی لیزر پالسی ستون ۱۱ (دوره ۲.۰ ثانیه) شوید و سپس تا خروجی (۱۴، ۸) پایین بروید.',
        ],
        'variant_note': 'اعداد این مرحله برای همه شرکت‌کنندگان ثابت است.',
        'variant_rows': [],
    },
    2: {
        'concept': 'مدیریت دمای فیبر نوری (جلوگیری از Overheat ۱۰۰٪) در مسیر مارپیچ',
        'summary': 'سه لیزر پالسی ناهم‌فاز در مسیر قرار دارند؛ به‌جای ضربه‌های رگباری کلید جهت، هر دستور حرکت را در لحظه خاموشی شلیک کنید تا حرارت فیبر بالا نرود.',
        'optics': [],
        'safe_path': [
            (1, 1), (3, 1), (3, 3), (6, 3), (6, 5), (9, 5), (9, 8), (14, 8),
        ],
        'risk_path': [],
        'steps': [
            'از (۱، ۱) ← (۳، ۳) ← (۵، ۳) پیش بروید و پیش از ستون ۵ منتظر خاموشی لیزر پالسی اول (دوره ۱.۸ ثانیه) بمانید.',
            'در خانه (۶، ۳) همزمان حواستان به لیزر افقی سطر ۳ از راست (۱۴.۵، ۳.۵) باشد؛ بلافاصله پایین (۶، ۵) بیایید.',
            'سطر ۵ را به سمت راست تا (۹، ۵) طی کنید، زمان‌بندی لیزر پالسی ستون ۸ (سطرها ۶ تا ۸) را رعایت کرده و از (۹، ۸) به (۱۴، ۸) برسید.',
        ],
        'variant_note': 'اعداد این مرحله ثابت است.',
        'variant_rows': [],
    },
    3: {
        'concept': 'کلید فشار زمانی (Pressure Plate) و رفت‌وبرگشت سریع در مسیر فرعی',
        'summary': 'دروازه خروجی (۱۴، ۸) توسط لیزر ثابت g3 از (۱۲.۵، ۸.۵) بسته است؛ ابتدا باید کلید (۱۴، ۱) را لمس کنید تا g3 به مدت ۶.۵ ثانیه خاموش شود.',
        'optics': [],
        'safe_path': [
            (1, 1), (5, 1), (5, 5), (14, 5), (14, 3), (8, 3), (8, 1), (14, 1),
            (8, 1), (8, 3), (14, 3), (14, 5), (14, 8),
        ],
        'risk_path': [],
        'steps': [
            'از (۱، ۱) ← (۵، ۱) ← (۵، ۵) به سمت راست (۱۴، ۵) رفته و به شاخه بالایی (۱۴، ۳) ← (۸، ۳) ← (۸، ۱) وارد شوید.',
            'دو لیزر پالسی ناهم‌فاز در ستون‌های ۹ و ۱۲ شاخه بالا قرار دارند؛ در تایمینگ خاموشی به (۱۴، ۱) برسید تا کلید g3 فعال شود.',
            'بلافاصله با ۶.۵ ثانیه فرصت طلایی همان شاخه بالا را برگردید و تا (۱۴، ۵) ← خروجی (۱۴، ۸) پایین بروید.',
        ],
        'variant_note': 'در این مرحله با فشردن کلید P در (۱۴، ۱)، نشانگر تایمر گیت g3 فعال می‌شود.',
        'variant_rows': [],
    },
    4: {
        'concept': 'درگ ریل‌تایم آینه دقیق روی میز M6 برای انحراف پرتوی مسدودکننده (بدون Beam Blocker)',
        'summary': 'لیزر ثابت (۱۴.۵، ۳.۵) کل عرض راهروی سطر ۳ را مسدود کرده است؛ یک آینه دقیق با زاویه ۱۳۵° روی (۱۳، ۳) قرار دهید تا پرتو مستقیماً به دیوار پایینی (۱۳، ۴) منحرف شود.',
        'optics': [
            {'cx': 13, 'cy': 3, 'kind': 'mirror', 'angle': 135},
        ],
        'safe_path': [
            (1, 1), (5, 1), (5, 3), (7, 3), (7, 5), (14, 5), (14, 8),
        ],
        'risk_path': [],
        'steps': [
            'آینه دقیق را از نوار ابزار روی حفره M6 خانه (۱۳، ۳) بگذارید و زاویه آن را روی ۱۳۵° (یا ۴۵° به سمت دیوار بالایی) تنظیم کنید.',
            'در زاویه ۱۳۵°، پرتوی افقی به سمت پایین (dx=0, dy=+1) بازتاب یافته و پس از ۰.۷ خانه وارد دیوار (۱۳، ۴) می‌شود و کل سطر ۳ باز می‌گردد.',
            'موش را از مسیر (۱، ۱) ← (۵، ۱) ← (۵، ۳) ← (۷، ۳) و سپس گلوگاه (۷، ۴) ← (۷، ۵) تا خروجی (۱۴، ۸) هدایت کرده و از لیزر پالسی ستون ۱۱ عبور کنید.',
        ],
        'variant_note': 'در زاویه ۱۳۵° هیچ بخش اضافی از میز توسط پرتوی بازتابی مسدود نمی‌شود.',
        'variant_rows': [],
    },
    5: {
        'concept': 'هدف‌گیری فتودتکتور استاندارد + گریز از لیزر چرخان رادار',
        'summary': 'منبع ثابت در (۱۰.۵، ۱.۵) به سمت پایین می‌تابد. آینه را در (۱۰، ۳) با زاویه ۴۵° قرار دهید تا پرتو مستقیماً وارد دتکتور (۱۳.۵، ۳.۵) شود.',
        'optics': [
            {'cx': 10, 'cy': 3, 'kind': 'mirror', 'angle': 45},
        ],
        'safe_path': [
            (1, 1), (7, 1), (7, 3), (9, 3), (9, 5), (14, 5), (14, 8),
        ],
        'risk_path': [],
        'steps': [
            'آینه دقیق را روی خانه (۱۰، ۳) با زاویه ۴۵° بگذارید: پرتوی عمودی رو به پایین دقیقاً ۹۰° به راست شکسته شده و در خانه (۱۳.۵، ۳.۵) دتکتور را قفل می‌کند.',
            'موش را پیش از ستون ۹ نگه دارید؛ پس از قفل شدن سبز رنگ دتکتور، لیزر ثابت تا خانه (۱۰، ۳) محدود می‌شود و گذرگاه (۹، ۴) کاملاً امن است.',
            'پشت سر هم‌پهلو با چرخش رادار مرکزی (۶.۵، ۵.۵) از (۹، ۵) تا (۱۴، ۵) دویده و به خروجی (۱۴، ۸) برسید.',
        ],
        'variant_note': 'پاسخ هندسی برای همه واریانت‌ها یکسان است (آینه ۴۵° بدون تضعیف توان).',
        'variant_rows': [],
    },
    6: {
        'concept': 'اپتیک هندسی و قانون شکست اسنل (n₁ sinθ₁ = n₂ sinθ₂) + سیستم دومسیره',
        'summary': 'دتکتور (۱۴.۵، ۲.۵) خارج از خط عمودی/افقی تک‌آینه است. منشور شیشه‌ای (n=1.5) را در (۹، ۳) با زاویه ۱۵° و آینه دقیق را در (۱۴، ۳) با زاویه ۱۳۵° قرار دهید.',
        'optics': [
            {'cx': 9, 'cy': 3, 'kind': 'prism', 'angle': 15},
            {'cx': 14, 'cy': 3, 'kind': 'mirror', 'angle': 135},
        ],
        'safe_path': [
            (1, 1), (6, 1), (6, 8), (14, 8),
        ],
        'risk_path': [
            (1, 1), (8, 1), (8, 4), (9, 4), (9, 5), (12, 5), (12, 6), (14, 6), (14, 8),
        ],
        'steps': [
            'منشور را در مسیر لیزر (۹.۵، ۱.۵) داخل خانه (۹، ۳) با زاویه ۱۵° (معادل هم‌ارز تقارن سه‌گوشه ۱۳۵° یا ۲۵۵°) قرار دهید تا پرتو پس از دو شکست متوالی تقریباً افقی به‌سمت راست (سطر ۳) منحرف شود.',
            'آینه دقیق را در خانه (۱۴، ۳) با زاویه ۱۳۵° بگذارید تا پرتوی رسیده به (۱۴.۵، ۳.۵) رو به بالا به دتکتور (۱۴.۵، ۲.۵) بازتاب شود.',
            'مسیر امن (بدون ریسک): از (۱، ۱) ← (۶، ۱) ← مستقیماً تا پایین (۶، ۸) ← (۱۴، ۸) بروید (کاملاً دور از لیزرهای پالسی).',
            'مسیر سریع ریسک‌پذیر (نشان ⚡): از سطر ۱ به (۸، ۱) ← (۹، ۵) ← ناحیه خطر (۱۲..۱۴، ۶) ← (۱۴، ۸) عبور کنید.',
        ],
        'variant_note': 'جایگاه منشور و آینه در همه واریانت‌ها یکسان است و هیچ افت جذبی اعمال نمی‌شود.',
        'variant_rows': [],
    },
    7: {
        'concept': 'تضعیف دقیق چگالی نوری (T = 10^-OD) + محافظت در برابر سوختن دتکتور',
        'summary': 'آینه (۹، ۳) با زاویه ۱۳۵° پرتوی سطر ۳ را رو به بالا به دتکتور (۹.۵، ۱.۵) می‌فرستد. پیش از چرخش نهایی آینه یا همزمان، فیلترهای ND لازم را بین (۳، ۳) تا (۷، ۳) بچینید تا دتکتور نسوزد!',
        'optics': [
            {'cx': 4, 'cy': 3, 'kind': 'nd_03', 'angle': 0},
            {'cx': 5, 'cy': 3, 'kind': 'nd_05', 'angle': 0},
            {'cx': 9, 'cy': 3, 'kind': 'mirror', 'angle': 135},
        ],
        'safe_path': [
            (1, 1), (1, 5), (14, 5), (14, 8),
        ],
        'risk_path': [
            (1, 1), (1, 5), (6, 5), (6, 6), (8, 6), (8, 7), (14, 7), (14, 8),
        ],
        'steps': [
            'ابتدا فیلترهای ND متناسب با واریانت فعلی را روی سطر ۳ (مثلاً خانه‌های ۴ و ۵) بچینید تا قبل از رسیدن پرتو به آینه، توان پرتو به محدوده هدف کاهش یابد و آلارم ۰.۵ ثانیه‌ای سوختن دتکتور فعال نشود (برای کسب نشان تک‌تیرانداز 🎯).',
            'سپس آینه دقیق را در (۹، ۳) با زاویه ۱۳۵° قرار دهید تا پرتوی افقی به سمت بالا به دتکتور (۹.۵، ۱.۵) بازتاب شود.',
            'مسیر امن: از ستون ۱ به پایین (۱، ۵) و بعد همگام با حرکت لیزر ریلی (۵.۵..۱۳.۵، ۵.۵) از سطر ۵ عبور کرده و به (۱۴، ۸) بروید.',
            'مسیر ریسک‌پذیر ⚡: از (۶، ۵) به ناحیه (۶..۸، ۶) ← (۸، ۷) ← (۱۴، ۷) ← (۱۴، ۸) حرکت کنید (عبور از کنار لیزر پالسی سطر ۷).',
        ],
        'variant_note': 'از فرمول T = P₀ × 10^(-∑OD) برای ترکیب دقیق فیلترها در هر واریانت استفاده کنید:',
        'variant_rows': [
            {
                'label': f"واریانت ۱ (100 → 16 ± 2 mW)",
                'solution': "ND 0.3 + ND 0.5 (OD = 0.8) → 15.85 mW + آینه (۹، ۳) ۱۳۵° (۱ فیلتر بدون استفاده = پاداش اضافی)",
            },
            {
                'label': f"واریانت ۲ (120 → 19 ± 2 mW)",
                'solution': "ND 0.3 + ND 0.5 (OD = 0.8) → 19.02 mW + آینه (۹، ۳) ۱۳۵°",
            },
            {
                'label': f"واریانت ۳ (200 → 10 ± 1.8 mW)",
                'solution': "ND 0.3 + ND 1.0 (OD = 1.3) → 10.02 mW + آینه (۹، ۳) ۱۳۵°",
            },
            {
                'label': f"واریانت ۴ (250 → 8 ± 1.5 mW)",
                'solution': "ND 0.5 + ND 1.0 (OD = 1.5) → 7.91 mW + آینه (۹، ۳) ۱۳۵°",
            },
            {
                'label': f"واریانت ۵ (500 → 8 ± 1.5 mW)",
                'solution': "ND 0.3 + ND 0.5 + ND 1.0 (OD = 1.8) → 7.92 mW + آینه (۹، ۳) ۱۳۵°",
            },
        ],
    },
    8: {
        'concept': 'تقسیم‌کننده ۵۰/۵۰ و قانون مالوس (I = I₀ cos²Δθ) روی دو دتکتور همزمان',
        'summary': 'ابتدا قطبش‌گر (۸، ۳) و آینه پایین (۵، ۶) ۴۵° را بگذارید؛ سپس با تقسیم‌کننده ۵۰/۵۰ در (۵، ۳) با زاویه ۴۵° شاخه عبوری را به D2 (۸.۵، ۶.۵) و شاخه بازتابی را به قطبش‌گر و D1 (۱۱.۵، ۳.۵) بفرستید.',
        'optics': [
            {'cx': 5, 'cy': 3, 'kind': 'splitter', 'angle': 45},
            {'cx': 8, 'cy': 3, 'kind': 'polarizer', 'angle': 30},
            {'cx': 5, 'cy': 6, 'kind': 'mirror', 'angle': 45},
        ],
        'safe_path': [
            (1, 1), (1, 5), (2, 5), (2, 8), (14, 8),
        ],
        'risk_path': [
            (1, 1), (1, 5), (2, 5), (2, 8), (14, 8), (14, 6), (14, 8),
        ],
        'steps': [
            'ابتدا آینه (۵، ۶) را روی ۴۵° و قطبش‌گر (۸، ۳) را پیشاپیش روی زاویه دقیق θ مطابق جدول واریانت زیر تنظیم کنید تا در اولین تابش، دتکتور ۱ آلارم سوختن ندهد!',
            'سپس تقسیم‌کننده ۵۰/۵۰ را روی (۵، ۳) با زاویه ۴۵° بگذارید: ۵۰٪ توان رو به پایین به آینه (۵، ۶) ← D2 (۸.۵، ۶.۵) و ۵۰٪ توان رو به راست از درون قطبش‌گر (۸، ۳) ← D1 (۱۱.۵، ۳.۵) می‌رسد.',
            'مسیر کاملاً امن (دور از هر دو شاخه پرتو): از ستون ۱ به (۱، ۵) ← (۲، ۵) ← (۲، ۸) ← سطر ۸ به خروجی (۱۴، ۸) بروید و مراقب لیزر پالسی ستون ۶ باشید.',
            'برای نشان ریسک‌پذیر ⚡ می‌توانید پس از رسیدن به (۱۴، ۷)، در تایمینگ امن رادار یک قدم وارد (۱۴، ۶) شده و به (۱۴، ۸) برگردید (یا از (۱۱..۱۴، ۵) بگذرید).',
        ],
        'variant_note': 'محاسبه دقیق زاویه قطبش‌گر θ در قانون مالوس (Δθ = θ − pol₀):',
        'variant_rows': [
            {
                'label': "واریانت ۱: 80 mW, pol=0° | D2=40 | D1=30±2 mW",
                'solution': "cos²(Δθ) = 30/40 = 0.75 ⇒ θ = 30° (یا 150°)",
            },
            {
                'label': "واریانت ۲: 80 mW, pol=0° | D2=40 | D1=20±2 mW",
                'solution': "cos²(Δθ) = 20/40 = 0.50 ⇒ θ = 45° (یا 135°)",
            },
            {
                'label': "واریانت ۳: 100 mW, pol=15° | D2=50 | D1=25±2 mW",
                'solution': "cos²(θ − 15°) = 25/50 = 0.50 ⇒ θ = 60° (یا 150°)",
            },
            {
                'label': "واریانت ۴: 120 mW, pol=30° | D2=60 | D1=15±2 mW",
                'solution': "cos²(θ − 30°) = 15/60 = 0.25 ⇒ θ = 90° (یا 150°)",
            },
        ],
    },
    9: {
        'concept': 'تفکیک طول‌موج با آینه دیکروئیک (R:635 / T:532) + فوکوس عدسی (f=4 M6) + ردیابی 1064nm IR',
        'summary': 'ابتدا عدسی (f=4) را دقیقاً در (۱۰، ۲) یعنی ۴ واحد M6 پیش از دتکتور (۱۴.۵، ۲.۵) قرار دهید، سپس دیکروئیک را با زاویه ۱۳۵° در (۹، ۲) بگذارید تا 635nm مستقیم بالا داخل دیوار برود و آینه اضافی دست‌نخورده بماند (+۷۷۰ امتیاز)!',
        'optics': [
            {'cx': 9, 'cy': 2, 'kind': 'dichroic', 'angle': 135},
            {'cx': 10, 'cy': 2, 'kind': 'lens', 'angle': 0},
        ],
        'safe_path': [
            (1, 1), (2, 1), (2, 5), (7, 5), (7, 7), (14, 7), (14, 8),
        ],
        'risk_path': [
            (1, 1), (2, 1), (2, 5), (13, 5), (13, 6), (14, 6), (14, 8),
        ],
        'steps': [
            'ابتدا عدسی همگرا را در (۱۰، ۲) قرار دهید (مرکز ۱۰.۵ تا دتکتور ۱۴.۵ دقیقاً ۴.۰ خانه M6 است که کمربند باریک پرتو روی روزنه می‌نشیند).',
            'سپس دیکروئیک را در (۹، ۲) با زاویه ۱۳۵° بگذارید: طول‌موج خطرناک 635nm با زاویه ۹۰° رو به بالا به دیوار (۹، ۰) منحرف می‌شود و طول‌موج 532nm مستقیم از عدسی عبور کرده و دتکتور را قفل می‌کند (آینه موجودی را مصرف نکنید تا پاداش P_opt بگیرید!).',
            'مسیر امن: از (۱، ۱) ← (۲، ۵) ← (۷، ۵) ← (۷، ۷) تا (۱۴، ۷) ← (۱۴، ۸) بین دو رادار چرخان حرکت کنید.',
            'کمین مادون‌قرمز (1064 nm IR) و مسیر ریسک ⚡: یک لیزر پالسی نامرئی 1064nm از (۱۲.۵، ۶.۵) رو به راست از درون riskZone (۱۳..۱۴، ۶) می‌تابد؛ پیش از عبور از (۱۳..۱۴، ۶)، نشانگر موس (کارت سبز فسفری IR) را روی آن نگه دارید تا فاز خاموشی پالس را ببینید.',
        ],
        'variant_note': 'موقعیت دیکروئیک و عدسی در همه واریانت‌ها ثابت است (توان قرمز و سبز برابر، بدون نیاز به ND).',
        'variant_rows': [],
    },
    10: {
        'concept': 'آزمون جامع فینال: دیکروئیک + تضعیف OD + کانون f=4 + اسپلیتر ۵۰/۵۰ + قانون مالوس + 1064nm IR',
        'summary': 'دیکروئیک (۷، ۲) ۴۵° شاخه 635nm را پایین به آینه (۷، ۵) ۴۵° و قطبش‌گر (۹، ۵) هدایت می‌کند و 532nm مستقیم از فیلترهای ND روی (۸، ۲)/(۹، ۲) و عدسی (۱۰، ۲) می‌گذرد. ترتیب کاشت (ابتدا تضعیف/قطبش، در پایان دیکروئیک!) جلوی سوختن دتکتورها را می‌گیرد.',
        'optics': [
            {'cx': 7, 'cy': 2, 'kind': 'dichroic', 'angle': 45},
            {'cx': 8, 'cy': 2, 'kind': 'nd_03', 'angle': 0},
            {'cx': 9, 'cy': 2, 'kind': 'nd_05', 'angle': 0},
            {'cx': 10, 'cy': 2, 'kind': 'lens', 'angle': 0},
            {'cx': 7, 'cy': 5, 'kind': 'mirror', 'angle': 45},
            {'cx': 8, 'cy': 5, 'kind': 'splitter', 'angle': 45},
            {'cx': 9, 'cy': 5, 'kind': 'polarizer', 'angle': 30},
        ],
        'safe_path': [
            (1, 1), (1, 5), (6, 5), (6, 7), (14, 7), (14, 8),
        ],
        'risk_path': [
            (1, 1), (1, 5), (6, 5), (6, 7), (12, 7), (12, 6), (12, 7), (14, 7), (14, 8),
        ],
        'steps': [
            'قاعده طلایی بدون آلارم (تک‌تیرانداز 🎯): قبل از گذاشتن دیکروئیک، تمام المان‌های پایین‌دست را بچینید: (۱۰، ۲) عدسی f=4 + فیلترهای ND مناسب در (۸، ۲)/(۹، ۲) + آینه (۷، ۵) ۴۵° + (در صورت نیاز واریانت) تقسیم‌کننده (۸، ۵) ۴۵° (شاخه هدررفت مستقیم داخل دیوار (۸، ۶)) + قطبش‌گر (۹، ۵) با زاویه θ دقیق.',
            'در انتها دیکروئیک (۷، ۲) ۴۵° را بگذارید تا همزمان 532nm از مسیر بالا و 635nm از مسیر پایین بدون هیچ اضافه-توان لحظه‌ای روی دتکتورها قفل شوند.',
            'لیزر نامرئی 1064nm IR: از (۶.۵، ۸.۵) عمودی رو به بالا روی ستون ۶ می‌تابد (پالسی با دوره ۱.۵۵s)! برای عبور ایمن از ستون ۶ در سطرهای ۵ یا ۷، با کارت IR سبز فسفری نشانگر موس زمان خاموشی آن را رصد کنید.',
            'پس از عبور به نیمه راست، از ریل متحرک سطر ۷ گذشته و از (۱۴، ۷) وارد خروجی (۱۴، ۸) شوید (برای نشان ⚡ یک قدم داخل گلوگاه (۱۲، ۶) بالای (۱۲، ۷) رفته و بازگردید یا در مسیر باز شتاب بگیرید).',
        ],
        'variant_note': 'تطبیق دقیق فیلترهای ND و قانون مالوس برای هر ۴ واریانت مرحله ۱۰:',
        'variant_rows': [
            {
                'label': "واریانت ۱: Green 100→16±2 | Red 80 (pol 0°)→30±2",
                'solution': "سبز: ND 0.3 + ND 0.5 + عدسی (۱۰، ۲) → 15.85 mW | قرمز: آینه (۷، ۵) ۴۵° + اسپلیتر (۸، ۵) ۴۵° + قطبش‌گر (۹، ۵) θ=30° → 30.0 mW",
            },
            {
                'label': "واریانت ۲: Green 100→32±3 | Red 80 (pol 0°)→20±2",
                'solution': "سبز: فقط ND 0.5 + عدسی (۱۰، ۲) → 31.62 mW | قرمز: آینه (۷، ۵) ۴۵° + قطبش‌گر (۹، ۵) θ=60° (بدون اسپلیتر!) → 20.0 mW",
            },
            {
                'label': "واریانت ۳: Green 120→19±2 | Red 100 (pol 15°)→25±2",
                'solution': "سبز: ND 0.3 + ND 0.5 + عدسی (۱۰، ۲) → 19.02 mW | قرمز: آینه (۷، ۵) ۴۵° + قطبش‌گر (۹، ۵) θ=75° (بدون اسپلیتر!) → 25.0 mW",
            },
            {
                'label': "واریانت ۴: Green 60→30±3 | Red 120 (pol 30°)→15±2",
                'solution': "سبز: فقط ND 0.3 + عدسی (۱۰، ۲) → 30.07 mW | قرمز: آینه (۷، ۵) ۴۵° + اسپلیتر (۸، ۵) ۴۵° (الزامی) + قطبش‌گر (۹، ۵) θ=90° → 15.0 mW",
            },
        ],
    },
}


@lru_cache(maxsize=1)
def _load_opto_levels():
    levels_path = Path(__file__).resolve().with_name('opto_levels.json')
    return json.loads(levels_path.read_text(encoding='utf-8'))


def _refract_snell(dx, dy, nx, ny, n1, n2):
    dot = dx * nx + dy * ny
    if dot > 0:
        nx, ny, dot = -nx, -ny, -dot
    cos_i = -dot
    eta = n1 / n2
    k = 1.0 - eta * eta * (1.0 - cos_i * cos_i)
    if k < 0:
        return dx + 2 * cos_i * nx, dy + 2 * cos_i * ny, True
    t = eta * cos_i - math.sqrt(k)
    tx, ty = eta * dx + t * nx, eta * dy + t * ny
    norm = math.hypot(tx, ty) or 1.0
    return tx / norm, ty / norm, False


def _trace_prism(ox, oy, dx, dy, cx, cy, angle_deg, n_glass=1.5):
    pcx, pcy = cx + 0.5, cy + 0.5
    base = angle_deg * math.pi / 180.0
    verts = [
        [
            pcx + 0.36 * math.cos(base + (k * 120 + 60) * math.pi / 180.0),
            pcy + 0.36 * math.sin(base + (k * 120 + 60) * math.pi / 180.0),
        ]
        for k in range(3)
    ]
    edges = []
    for k in range(3):
        x1, y1 = verts[k]
        x2, y2 = verts[(k + 1) % 3]
        ex, ey = x2 - x1, y2 - y1
        edge_len = math.hypot(ex, ey) or 1.0
        edges.append((x1, y1, x2, y2, ey / edge_len, -ex / edge_len))

    best = None
    for idx, (x1, y1, x2, y2, nx, ny) in enumerate(edges):
        if dx * nx + dy * ny >= -1e-6:
            continue
        sx, sy = x2 - x1, y2 - y1
        denom = dx * sy - dy * sx
        if abs(denom) < 1e-8:
            continue
        t = ((x1 - ox) * sy - (y1 - oy) * sx) / denom
        u = ((x1 - ox) * dy - (y1 - oy) * dx) / denom
        if t > 1e-5 and 0 <= u <= 1 and (not best or t < best[0]):
            best = (t, ox + t * dx, oy + t * dy, nx, ny, idx)
    if not best:
        return None

    _, hx, hy, nx, ny, cur_idx = best
    cdx, cdy, _ = _refract_snell(dx, dy, nx, ny, 1.0, n_glass)
    pts = [(hx, hy)]
    for _ in range(4):
        best_exit = None
        for idx, (x1, y1, x2, y2, enx, eny) in enumerate(edges):
            if idx == cur_idx:
                continue
            sx, sy = x2 - x1, y2 - y1
            denom = cdx * sy - cdy * sx
            if abs(denom) < 1e-8:
                continue
            t = ((x1 - hx) * sy - (y1 - hy) * sx) / denom
            u = ((x1 - hx) * cdy - (y1 - hy) * cdx) / denom
            if t > 1e-5 and -1e-6 <= u <= 1 + 1e-6 and (not best_exit or t < best_exit[0]):
                best_exit = (t, hx + t * cdx, hy + t * cdy, enx, eny, idx)
        if not best_exit:
            break
        _, hx, hy, enx, eny, cur_idx = best_exit
        pts.append((hx, hy))
        odx, ody, tir = _refract_snell(cdx, cdy, enx, eny, n_glass, 1.0)
        if not tir:
            return {'ex': hx, 'ey': hy, 'odx': odx, 'ody': ody, 'pts': pts}
        cdx, cdy = odx, ody
    return None


def _hit_optic(px, py, opt):
    ox, oy = opt['cx'] + 0.5, opt['cy'] + 0.5
    if opt['kind'] in ('mirror', 'splitter', 'dichroic'):
        rad = opt['angle'] * math.pi / 180.0
        tx, ty = math.cos(rad), math.sin(rad)
        dx, dy = px - ox, py - oy
        return abs(dx * tx + dy * ty) <= 0.39 and abs(-dx * ty + dy * tx) <= 0.14
    return math.hypot(px - ox, py - oy) <= 0.35


def simulate_level_beams(lvl, placed, include_pulsing=False):
    """Run exact physics raytracer over ``lvl`` & ``placed`` returning (ok, det_hits, segments)."""
    segments = []
    placed_map = {(p['cx'], p['cy']): p for p in placed}
    lvl_map = lvl['map']
    detectors = lvl.get('detectors') or []
    det_hits = [[] for _ in detectors]

    def add_seg(x1, y1, x2, y2, wl, power, style='solid', gate_id=None):
        segments.append({
            'gx1': x1, 'gy1': y1, 'gx2': x2, 'gy2': y2,
            'x1': round(x1 * CELL_PX, 1),
            'y1': round(y1 * CELL_PX, 1),
            'x2': round(x2 * CELL_PX, 1),
            'y2': round(y2 * CELL_PX, 1),
            'wl': wl,
            'power': power,
            'style': style,
            'gate_id': gate_id,
        })

    def trace_packet(ox, oy, dx, dy, power, wl, pol=0, focus_rem=None, depth=0, ignore_cell=None, style='solid', gate_id=None):
        if depth > 14 or power < 0.08:
            return
        step = 0.05
        x, y = ox, oy
        sx, sy = math.floor(ox), math.floor(oy)
        rem_f = focus_rem
        for _ in range(500):
            x += dx * step
            y += dy * step
            if rem_f is not None:
                rem_f -= step
            cx, cy = math.floor(x), math.floor(y)
            if cy < 0 or cy >= ROWS or cx < 0 or cx >= COLS:
                add_seg(ox, oy, x, y, wl, power, style, gate_id)
                return
            if lvl_map[cy][cx] == '#':
                if depth == 0 and cx == sx and cy == sy:
                    continue
                add_seg(ox, oy, x, y, wl, power, style, gate_id)
                return
            for d_idx, det in enumerate(detectors):
                if math.hypot(x - det['x'], y - det['y']) < 0.28:
                    focused = (not det.get('needsFocus')) or (rem_f is not None and abs(rem_f) <= 0.62)
                    if style == 'solid':
                        det_hits[d_idx].append({'wl': wl, 'power': round(power, 4), 'focused': focused})
                    add_seg(ox, oy, det['x'], det['y'], wl, power, style, gate_id)
                    return
            key = (cx, cy)
            if key != ignore_cell and key in placed_map:
                opt = placed_map[key]
                if _hit_optic(x, y, opt):
                    k = opt['kind']
                    px, py = cx + 0.5, cy + 0.5
                    if k == 'prism':
                        pr = _trace_prism(x - dx * 0.32, y - dy * 0.32, dx, dy, cx, cy, opt['angle'], 1.5)
                        if pr and len(pr['pts']) >= 2:
                            add_seg(ox, oy, pr['pts'][0][0], pr['pts'][0][1], wl, power, style, gate_id)
                            for ps in range(len(pr['pts']) - 1):
                                add_seg(pr['pts'][ps][0], pr['pts'][ps][1], pr['pts'][ps + 1][0], pr['pts'][ps + 1][1], wl, power, style, gate_id)
                            trace_packet(pr['ex'], pr['ey'], pr['odx'], pr['ody'], power, wl, pol, rem_f, depth + 1, key, style, gate_id)
                            return
                        add_seg(ox, oy, px, py, wl, power, style, gate_id)
                        return
                    add_seg(ox, oy, px, py, wl, power, style, gate_id)
                    if k == 'mirror' or (k == 'dichroic' and wl == 635):
                        rad = opt['angle'] * math.pi / 180.0
                        nx, ny = -math.sin(rad), math.cos(rad)
                        dot = dx * nx + dy * ny
                        rdx, rdy = dx - 2 * dot * nx, dy - 2 * dot * ny
                        norm = math.hypot(rdx, rdy) or 1.0
                        trace_packet(px, py, rdx / norm, rdy / norm, power, wl, pol, rem_f, depth + 1, key, style)
                        return
                    if k == 'splitter':
                        rad_s = opt['angle'] * math.pi / 180.0
                        nx_s, ny_s = -math.sin(rad_s), math.cos(rad_s)
                        dot_s = dx * nx_s + dy * ny_s
                        rdx_s, rdy_s = dx - 2 * dot_s * nx_s, dy - 2 * dot_s * ny_s
                        norm_s = math.hypot(rdx_s, rdy_s) or 1.0
                        trace_packet(px, py, rdx_s / norm_s, rdy_s / norm_s, power * 0.5, wl, pol, rem_f, depth + 1, key, style)
                        trace_packet(px, py, dx, dy, power * 0.5, wl, pol, rem_f, depth + 1, key, style)
                        return
                    if k.startswith('nd_'):
                        od = 0.3 if k == 'nd_03' else (0.5 if k == 'nd_05' else 1.0)
                        trace_packet(px, py, dx, dy, power * (10 ** (-od)), wl, pol, rem_f, depth + 1, key, style)
                        return
                    if k == 'polarizer':
                        delta = (opt['angle'] - pol) * math.pi / 180.0
                        p_out = power * (math.cos(delta) ** 2)
                        trace_packet(px, py, dx, dy, p_out, wl, opt['angle'] % 180, rem_f, depth + 1, key, style)
                        return
                    if k == 'lens':
                        trace_packet(px, py, dx, dy, power, wl, pol, 4.0, depth + 1, key, style)
                        return
                    trace_packet(px, py, dx, dy, power, wl, pol, rem_f, depth + 1, key, style)
                    return
        add_seg(ox, oy, x, y, wl, power, style, gate_id)

    for lsr in lvl.get('lasers') or []:
        ltype = lsr.get('type')
        if ltype == 'static':
            trace_packet(lsr['x'], lsr['y'], lsr['dx'], lsr['dy'], lsr['power'], lsr['wl'], lsr.get('pol', 0), gate_id=lsr.get('gateId'))
        elif ltype == 'dual':
            trace_packet(lsr['x'], lsr['y'], lsr['dx'], lsr['dy'], lsr['power'], lsr['wl'], lsr.get('pol', 0))
            trace_packet(lsr['x'], lsr['y'], lsr['dx'], lsr['dy'], lsr['power2'], lsr['wl2'], lsr.get('pol', 0))
        elif ltype == 'pulsing' and include_pulsing:
            style = 'ir' if lsr.get('wl') == 1064 else 'pulse'
            trace_packet(lsr['x'], lsr['y'], lsr['dx'], lsr['dy'], lsr['power'], lsr['wl'], lsr.get('pol', 0), style=style)

    all_good = True
    any_bad = False
    for d_idx, det in enumerate(detectors):
        hits = det_hits[d_idx]
        if any(
            h['wl'] != det['wl']
            or h['power'] > det['targetPower'] + det['tolPower'] + 1e-4
            or (det.get('needsFocus') and not h['focused'])
            for h in hits
        ):
            any_bad = True
            all_good = False
        if not any(
            h['wl'] == det['wl']
            and abs(h['power'] - det['targetPower']) <= det['tolPower'] + 1e-4
            and (not det.get('needsFocus') or h['focused'])
            for h in hits
        ):
            all_good = False
    return all_good, any_bad, det_hits, segments


def _trace_rays_px(lvl, placed):
    """Trace all static/dual/pulsing/ir beam segments into SVG pixel coords."""
    _, _, _, segments = simulate_level_beams(lvl, placed, include_pulsing=True)
    return segments


def _cell_polyline_pts(points):
    return ' '.join(f"{int((cx + 0.5) * CELL_PX)},{int((cy + 0.5) * CELL_PX)}" for cx, cy in points)


def _rotate_plate_coords(opt):
    cx_px = int((opt['cx'] + 0.5) * CELL_PX)
    cy_px = int((opt['cy'] + 0.5) * CELL_PX)
    rad = math.radians(opt.get('angle', 0))
    half = 14
    dx, dy = math.cos(rad) * half, math.sin(rad) * half
    return {
        **opt,
        'px': cx_px,
        'py': cy_px,
        'lx1': round(cx_px - dx, 1),
        'ly1': round(cy_px - dy, 1),
        'lx2': round(cx_px + dx, 1),
        'ly2': round(cy_px + dy, 1),
        'label': KIND_LABELS.get(opt['kind'], opt['kind']),
        'short': KIND_SHORT.get(opt['kind'], opt['kind']),
    }


def _variant_rows_for_stage(lid, static_rows):
    from content.yalda import MAZE_LEVEL_VARIANTS

    if lid == 5:
        return [
            {
                'label': f"واریانت {i + 1}: P₀ = {v['power']} mW ← هدف {v['target']} ± {v['tol']} mW",
                'solution': f"آینه در (۱۰، ۳) با زاویه ۴۵° → توان برخوردی دقیقاً {v['power']} mW روی دتکتور",
            }
            for i, v in enumerate(MAZE_LEVEL_VARIANTS[5])
        ]
    if lid == 6:
        return [
            {
                'label': f"واریانت {i + 1}: P₀ = {v['power']} mW ← هدف {v['target']} ± {v['tol']} mW",
                'solution': "منشور (۹، ۳) زاویه ۱۵° (یا ۱۳۵° / ۲۵۵°) + آینه (۱۴، ۳) زاویه ۱۳۵°",
            }
            for i, v in enumerate(MAZE_LEVEL_VARIANTS[6])
        ]
    if lid == 9:
        return [
            {
                'label': f"واریانت {i + 1}: 532nm {v['p_green']} mW & 635nm {v['p_red']} mW ← هدف {v['target']} ± {v['tol']} mW",
                'solution': "دیکروئیک (۹، ۲) ۱۳۵° + عدسی (۱۰، ۲) | آینه اضافی رزرو برای حداکثر P_opt",
            }
            for i, v in enumerate(MAZE_LEVEL_VARIANTS[9])
        ]
    return static_rows


def build_stage_schematics():
    """Return structured, verified schematic guides + SVG geometry for stages 1..10."""
    guides = []
    for lvl in _load_opto_levels():
        lid = lvl['id']
        meta = STAGE_SOLUTIONS.get(lid, {})
        lvl_map = lvl['map']
        walls = []
        holes = []
        start_cell = exit_cell = None
        for y in range(ROWS):
            for x in range(COLS):
                ch = lvl_map[y][x]
                if ch == '#':
                    walls.append({'x': x * CELL_PX, 'y': y * CELL_PX})
                else:
                    holes.append({'cx': (x + 0.5) * CELL_PX, 'cy': (y + 0.5) * CELL_PX})
                    if ch == 'S':
                        start_cell = {'x': x * CELL_PX, 'y': y * CELL_PX, 'cx': int((x + 0.5) * CELL_PX), 'cy': int((y + 0.5) * CELL_PX)}
                    elif ch == 'E':
                        exit_cell = {'x': x * CELL_PX, 'y': y * CELL_PX, 'cx': int((x + 0.5) * CELL_PX), 'cy': int((y + 0.5) * CELL_PX)}

        placed_optics = [_rotate_plate_coords(o) for o in meta.get('optics', [])]
        rays = _trace_rays_px(lvl, meta.get('optics', []))
        lasers_px = []
        for lsr in lvl.get('lasers') or []:
            lasers_px.append({
                'cx': int(lsr['x'] * CELL_PX),
                'cy': int(lsr['y'] * CELL_PX),
                'x2': int((lsr.get('x2', lsr['x'])) * CELL_PX),
                'y2': int((lsr.get('y2', lsr['y'])) * CELL_PX),
                'type': lsr.get('type'),
                'wl': lsr.get('wl'),
            })

        detectors_px = [
            {
                'cx': int(d['x'] * CELL_PX),
                'cy': int(d['y'] * CELL_PX),
                'label': d.get('label', ''),
                'wl': d.get('wl'),
                'needs_focus': bool(d.get('needsFocus')),
            }
            for d in (lvl.get('detectors') or [])
        ]

        plates_px = [
            {'cx': int(p['x'] * CELL_PX), 'cy': int(p['y'] * CELL_PX), 'dur': p.get('duration', 6.5)}
            for p in (lvl.get('plates') or [])
        ]

        rz = lvl.get('riskZone')
        risk_rect = None
        if rz:
            risk_rect = {
                'x': rz['x1'] * CELL_PX + 2,
                'y': rz['y1'] * CELL_PX + 2,
                'w': (rz['x2'] - rz['x1'] + 1) * CELL_PX - 4,
                'h': (rz['y2'] - rz['y1'] + 1) * CELL_PX - 4,
            }

        inv_items = [f"{KIND_LABELS.get(k, k)} ×{v}" for k, v in (lvl.get('inventory') or {}).items() if v]
        guides.append({
            'id': lid,
            'name': lvl['name'],
            'mult': lvl['mult'],
            'concept': meta.get('concept', ''),
            'summary': meta.get('summary', ''),
            'inventory_items': inv_items,
            'walls': walls,
            'holes': holes,
            'start': start_cell,
            'exit': exit_cell,
            'lasers': lasers_px,
            'detectors': detectors_px,
            'plates': plates_px,
            'risk_rect': risk_rect,
            'rays': rays,
            'optics': placed_optics,
            'safe_poly': _cell_polyline_pts(meta.get('safe_path', [])),
            'risk_poly': _cell_polyline_pts(meta.get('risk_path', [])),
            'steps': meta.get('steps', []),
            'variant_note': meta.get('variant_note', ''),
            'variant_rows': _variant_rows_for_stage(lid, meta.get('variant_rows', [])),
        })
    return guides


@never_cache
def superadmin_opto_solutions(request):
    """Strictly superuser-only view rendering schematic solutions for stages 1..10."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return HttpResponseRedirect(f"{reverse('creator_admin:login')}?next={request.path}")
    if not (user.is_active and user.is_staff and user.is_superuser):
        raise PermissionDenied('این راهنمای شماتیک منحصراً برای سوپر ادمین (Super Admin) قابل دسترسی است.')

    from admin_sites import creator_admin_site

    context = {
        **creator_admin_site.each_context(request),
        'title': 'راهنمای شماتیک مراحل هزارتوی اپتوژنتیک (فقط سوپر ادمین)',
        'guides': build_stage_schematics(),
        'cols_range': range(COLS),
        'rows_range': range(ROWS),
        'col_labels': [{'x': x * CELL_PX + CELL_PX / 2, 'label': str(x)} for x in range(COLS)],
        'row_labels': [{'y': y * CELL_PX + CELL_PX / 2 + 4, 'label': str(y)} for y in range(ROWS)],
    }
    request.current_app = creator_admin_site.name
    response = TemplateResponse(request, 'admin/opto_maze_solutions.html', context)
    response['Cache-Control'] = 'no-store, private'
    return response
