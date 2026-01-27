# Tutor Marketplace Bot Architecture

## Roles and flows
- Teacher onboarding: accept offer and rules, create profile, configure services (subject + duration + price).
- Student onboarding: select subject, browse teachers, create request (topic/date/comment), pick a slot, pay, chat unlocks.
- Scheduling: teachers publish availability for the next 14 days; bookings close 90 minutes before start.
- Compliance: weekly quota (>= 5 completed orders) can trigger a temporary block when violated.
- Subscription: teacher profile stores subscription period; active subscription + quota compliance unlocks visibility.

## Core data model
- users -> teacher_profiles (1:1), student_profiles (1:1)
- subjects (seeded: primary, english, french, algebra)
- service_types (duration/kind), teacher_services (teacher + subject + service_type + price)
- availability_slots (teacher + start/end + status)
- bookings (student + teacher + subject + service_type + slot, price snapshot, statuses)
- order_requests (student -> teacher + service, topic + desired time, before booking/payment)
- payments (1:1 with booking)
- chat_sessions (1:1 with booking, opened on payment success)
- reviews (1:1 with booking, student -> teacher)
- legal_documents + legal_acceptances (offer/rules versions)
- teacher_restrictions (blocks for quota misses or manual actions)
- subscription window stored on teacher_profiles (start/end)

## Business rules
- schedule_horizon_days = 14
- min_booking_notice_minutes = 90
- weekly_quota_min_orders = 5 (rolling 7-day window)
- quota_block_days = 90
- subscription_default_days = 30

## Project layout
- bot.py: entrypoint, config loading, dispatcher init
- tg_bot/config.py: environment configuration
- tg_bot/db/: SQLAlchemy base, engine, init script
- tg_bot/models/: database schema and relationships
- tg_bot/handlers/: separated by role (common, student, teacher)
- tg_bot/services/: business logic boundaries (booking, payments, compliance)
- docs/architecture.md: system overview and rules

## Docker runtime
- Dockerfile: app container
- docker-compose.yml: bot + PostgreSQL
- .env.example: BOT_TOKEN, DATABASE_DSN, ADMIN_IDS, booking rules
