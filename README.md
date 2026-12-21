# Вишлист-бот для двоих

Telegram-бот: каждый кидает в него желанные подарки, партнёр смотрит список, берёт идеи и тайно отмечает «Беру это» (владелец отметок не видит). Перед датами бот напоминает и подкидывает идеи.

Стек: Python + FastAPI (вебхук) на Vercel, данные в Postgres (Neon).

## Как пользоваться
- Пришли боту текст, ссылку или фото с подписью, и это попадёт в твой вишлист.
- `/invite` — ссылка для партнёра, `/my`, `/gifts`, `/idea`, `/birthday 25.03`, `/anniversary 14.02`, `/dates`, `/unpair`.
- **Друзья:** `/share` даёт ссылку на твой вишлист. Друг открывает её и видит список, может забронировать подарок. Ты брони не видишь, а другие друзья видят только «занято» без имени. `/friends` — списки друзей, `/share_reset` — отключить всех и выпустить новую ссылку.
- Напоминания приходят за 14 дней, за 3 дня и в сам день (крон раз в сутки в 00:00 UTC = 09:00 по Токио).

## Локальный запуск (для проверки)
1. Создай бота у [@BotFather](https://t.me/BotFather) и скопируй токен.
2. `copy .env.example .env`, впиши `BOT_TOKEN` (остальное можно пустым, данные пойдут в `local.db`).
3. `.venv\Scripts\python run_local.py`
4. Тесты: `.venv\Scripts\python -m pytest -q`

## Деплой на Vercel
1. **База.** Зарегистрируйся на [neon.tech](https://neon.tech), создай проект и скопируй строку подключения (Connection string, лучше с `-pooler`).
2. **Секреты.** Придумай две случайные строки (буквы и цифры) для `WEBHOOK_SECRET` и `CRON_SECRET`.
3. **Деплой.** В папке проекта:
   ```
   vercel login
   vercel link
   vercel env add BOT_TOKEN
   vercel env add DATABASE_URL
   vercel env add WEBHOOK_SECRET
   vercel env add CRON_SECRET
   vercel --prod
   ```
   (`vercel env add` спросит значение и окружения: выбери Production.) Если добавлял переменные после деплоя, выполни `vercel --prod` ещё раз.
4. **Вебхук.** Положи те же `BOT_TOKEN` и `WEBHOOK_SECRET` в `.env` и выполни:
   ```
   .venv\Scripts\python scripts/set_webhook.py https://ТВОЙ-ПРОЕКТ.vercel.app
   ```
5. Открой бота и напиши `/start`.

## Заметки
- Vercel Hobby разрешает крон не чаще раза в день, этого хватает для напоминаний.
- Если на проекте включена «Deployment Protection» (Vercel Authentication), Telegram не достучится до вебхука: отключи её в Settings → Deployment Protection.
- Время напоминаний сдвигается переменной `TZ_OFFSET_HOURS` (по умолчанию 9, Токио).
