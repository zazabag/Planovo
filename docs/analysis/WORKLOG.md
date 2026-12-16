# Planovo Demo — Work Log

## TASK-33 · 16 декабря 2026 · Owl-14

Изменены только форма Planovo и сервис lead. Для выпуска обновлять одновременно site/index.html, site/js/site.js и deploy/planovo-external/lead/lead.py. Отдельно пересоздаётся только сервис lead. Внешний прокси, маршруты и сервисы КЭМС менять не нужно. При откате вернуть согласованные версии всех трёх файлов.

Проверки из корня проекта

- python -B -m unittest discover -s deploy/planovo-external/lead
- python -B scripts/test-lead-browser.py с Node, Playwright и Chromium
- node scripts/build-deploy.mjs

Одноразовый ключ действует 15 минут, привязан к временному коду сети. Минимальное время 1,5 секунды. Повторные заявки с одинаковыми данными в течение 10 минут не пересылаются. Лимиты и повторы отслеживаются в памяти одного процесса. После перезапуска браузер получит новый ключ при повторной проверке. Проверки снижают поток мусора, но автоматизация с полноценным браузером остаётся возможной.

В журнале контейнера planovo-pro-lead ищите событие lead по id из уведомления. utc хранит время UTC, result — исход проверки. Для сопоставления запросов network и browser содержат коды на основе HMAC с одноразовым ключом процесса. При перезапуске коды меняются. Точные адреса, строка User-Agent, имя, контакт, текст, полный URL перехода и произвольная строка запроса не записываются в журнал. Домен и три метки utm_source, utm_medium, utm_campaign передаёт браузер. Они могут отсутствовать или быть подменены. Не используйте персональные сведения в метках. Ловушка, отказ по времени и отказы отправки различимы в журнале. Старые события lead sent источника не содержат.

---
Task ID: 12
Agent: Cursor
Task: Мобильный лендинг v2 — skills с GitHub, карусели, touch

Work Log:
- Скачаны skills: responsive-design, mobile-design, responsive-testing, web-design-guidelines → `.cursor/skills/`
- Пересобран `site-mobile-landing.css`: clamp-типографика, 8px grid, touch 44px, safe-area
- Проблема — list rows; ниши/демо — horizontal scroll-snap; hero left-aligned
- Десктоп не тронут; docs RESPONSIVE §4.0, UPDATE-LOG, skills README

Stage Summary:
- Мобильный UI по best practices из community skills, отдельно от десктопа

---
Agent: Cursor
Task: Мобильный лендинг — отдельный компактный дизайн (не scaled desktop)

Work Log:
- `assets/site-mobile-landing.css` — mobile-only stylesheet (`media="(max-width: 768px)"`)
- `.mobile-layout` на `.landing-page` через `syncMobileLandingLayout()` в `site-legal.js`
- Компактные секции: problem rows, features 2-col, demos без min-height, hero/nav уменьшены
- `process-scroll.js` + CSS: режим `process-stack` — вертикальный стек без SVG min-height 1200px
- `docs/RESPONSIVE.md` §4.0 — спецификация мобильного layout

Stage Summary:
- Телефон получил отдельный UI; десктопный CSS на мобильном переопределяется, а не масштабируется

---
Agent: Cursor
Task: Бренд-логотип и полировка лендинга (фон, problem glow, mockup)

Work Log:
- Обработан логотип из исходника (календарь + лавандовый круг), `logo.png` 1024px, favicon
- Подключён на лендинге, legal-страницах и демо; runtime-подмена после React hydrate
- `landing-background.css` — единый фон; `problem-aura` — glow карточек «Проблема»
- Фикс mockup tabs height; hero-stats скрыт; process-scroll progress у последнего шага

Stage Summary:
- Лендинг визуально унифицирован, логотип крупнее и чётче

---
Task ID: 1
Agent: Main Coordinator
Task: Анализ источников (ScheduleKEMS, Planovo сайт, Planora.in)

Work Log:
- Проанализирован GitHub репозиторий ScheduleKEMS (Owl-14/ScheduleKEMS)
- Извлечены механики: три модуля (Public Viewer, Admin Panel, Teacher Cabinet), данные в localStorage, модель ScheduleCell, система чёт/нечёт недель
- Проанализирован сайт Planovo (zazabag.github.io/Planovo/)
- Извлечена дизайн-система: цвета (#6366f1/#8b5cf6/#a855f7), шрифт Inter, glass morphism, card-based UI
- Проанализирован сайт Planora.in
- Извлечены механики автогенерации: Google OR-Tools CP-SAT, constraint satisfaction, hard/soft constraints
- Документация анализа загружена на GitHub: docs/analysis/SCHEDULE-ANALYSIS.md

Stage Summary:
- Все три источника проанализированы
- Документация в docs/analysis/SCHEDULE-ANALYSIS.md на GitHub

---
Task ID: 2
Agent: Main Coordinator
Task: Разработка демо-приложения для учебных учреждений

Work Log:
- Созданы типы TypeScript (src/lib/schedule/types.ts)
- Созданы мок-данные с детерминистической генерацией (src/lib/schedule/mock-data.ts)
- Создан Zustand store (src/store/schedule-store.ts)
- Обновлены стили globals.css с темой Planovo
- Обновлён layout.tsx с шрифтом Inter и метаданными
- Создан PlanovoHeader с переключением ролей
- Создан PairCard — карточка пары (компактная/полная)
- Создан StudentView — расписание ученика с сеткой и now-индикатором
- Создан TeacherView — расписание и доступность преподавателя
- Создан AdminView — конструктор, автогенерация, обзор
- Создана главная страница page.tsx
- Исправлен баг с отсутствующим import useEffect в TeacherView
- Верификация через Agent Browser: все три вида работают корректно
- Код загружен на GitHub в demo/education/

Stage Summary:
- Полностью рабочее демо-приложение с тремя представлениями
- Ученик: расписание по группе, чёт/нечёт неделя, now-индикатор
- Преподаватель: личное расписание + редактор доступности
- Учебная часть: конструктор расписания + автогенерация + обзор
- Код на GitHub: https://github.com/zazabag/Planovo/tree/main/demo/education

---
Task ID: 3
Agent: Main Coordinator
Task: GitHub Pages обновление + анализ конкурентов + демо для спорта и клубов

Work Log:
- Проанализированы конкуренты спортивных секций: Sportlyzer, TeamSnap, Playpass, Mindbody, YCLIENTS, Придёшка, 1С:Фитнес и др.
- Проанализированы конкуренты клубов: Meetup, Eventbrite, Timepad, Calendly, Nexudus, Cobot и др.
- Ключевой вывод: никто не объединяет расписание + управление участниками + абонементы в одном продукте на русском
- Обновлён index.html на GitHub Pages: добавлена секция "Наши решения" с 3 демо-карточками
- Обновлён css/style.css: добавлены стили для демо-карточек (demos-grid, demo-card)
- Создан education.html: standalone HTML+React демо для учебных учреждений (2003 строки)
- Создан sports.html: standalone HTML+React демо для спортивных секций (890 строк)
  - Роли: Тренер, Клиент/Родитель, Администрация
  - Тренер: расписание тренировок, учёт посещаемости, группы
  - Клиент: запись на занятия, абонементы, расписание
  - Администрация: дашборд, управление секциями, отчёты
- Создан clubs.html: standalone HTML+React демо для клубов (938 строк)
  - Роли: Организатор, Участник
  - Организатор: календарь событий, создание событий, RSVP, посещаемость
  - Участник: просмотр событий, запись, уведомления
- Исправлены JSX-ошибки: WebkitBackgroundClip в sports.html, пропущенная скобка в clubs.html
- Все 3 демо верифицированы через Agent Browser на GitHub Pages
- Документация конкурентов: SPORTS-COMPETITOR-ANALYSIS.md, CLUBS-COMPETITOR-ANALYSIS.md

Stage Summary:
- GitHub Pages обновлён: https://zazabag.github.io/Planovo/
- Демо для учебных учреждений: https://zazabag.github.io/Planovo/education.html
- Демо для спортивных секций: https://zazabag.github.io/Planovo/sports.html
- Демо для клубов и мероприятий: https://zazabag.github.io/Planovo/clubs.html
- Все демо интерактивны и работают прямо в браузере
- Анализ конкурентов загружен в docs/analysis/

---
Task ID: 5
Agent: Owl-14
Task: Демо showcase — визуальный тур (education, sports, clubs)

Work Log:
- Переработаны education, sports, clubs под модель «визуальный пример + пояснения»
- ShowcaseBlock / ShowcaseDemoChrome: комментарий слева, UI справа
- Сетка Пн + Ср × 2 слота; упрощённые вкладки ролей
- Doodle SVG-фоны: assets/edu-doodle-pattern.svg, sports-doodle-pattern.svg, clubs-doodle-pattern.svg
- Обновлён docs/Demoplan.md

Stage Summary:
- Три standalone-демо на GitHub Pages с единой showcase-моделью
- PR: https://github.com/zazabag/Planovo/pull/2 (merged)

---
Task ID: 6
Agent: Owl-14
Task: Мобильная адаптация сайта и демо

Work Log:
- assets/site-mobile.css — лендинг, legal, форма заявки, cookie-баннер
- assets/demo-mobile.css — education / sports / clubs: шапка, showcase, сетки, табы
- Убраны жёсткие min-width у schedule-grid и avail-grid
- Подключение CSS на index, legal-страницах и демо HTML

Stage Summary:
- Сайт и три демо читаемы на экранах 375–768px
- PR: https://github.com/zazabag/Planovo/pull/3 (merged)

---
Task ID: 8
Agent: Owl-14
Task: Спецификация адаптивного интерфейса (RESPONSIVE.md)

Work Log:
- docs/RESPONSIVE.md — брейкпоинты xxs–2xl, правила по блокам лендинга/демо/legal
- Ссылки в Demoplan.md и planovo-design.mdc
- Чеклист тестирования и карта CSS-файлов

Stage Summary:
- Единый источник истины для responsive-вёрстки Planovo
- PR: https://github.com/zazabag/Planovo/pull/5 (merged)