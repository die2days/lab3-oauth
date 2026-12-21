# Лабораторна робота 3. Автентифікація через OAuth 2.0

Веб-застосунок на Flask з входом через Google, GitHub та Discord (authorization code flow). Робота лише через HTTPS із самопідписаним сертифікатом. LinkedIn не підключено: LinkedIn не дозволив створити сторінку компанії, потрібну для реєстрації застосунку (недостатньо контактів), тому замість нього використано Discord.

## Файли

| Файл | Призначення |
|---|---|
| `app.py` | Застосунок: сторінки /login, /auth/<провайдер>, /callback/<провайдер>, /profile, /logout |
| `run.sh` | Запуск із завантаженням змінних із `.env` |
| `.env.example` | Приклад змінних (Client ID та Client Secret) |
| `cert.pem`, `key.pem` | Самопідписаний сертифікат і ключ (ключ у git не зберігається) |

## Підготовка

    pip install flask requests
    openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 365 -subj "/C=UA/O=Lab3/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
    cp .env.example .env    # заповнити Client ID і Client Secret

У кожного провайдера потрібно зареєструвати застосунок і вказати redirect URI `<BASE_URL>/callback/<провайдер>`.

## Запуск

    ./run.sh

Застосунок слухає порт 8443 по HTTPS. Відкрити `<BASE_URL>/login`.

## Як працює authorization code flow

1. Користувач натискає кнопку провайдера, застосунок генерує випадковий `state`, зберігає його в сесії та перенаправляє користувача на сторінку авторизації провайдера з параметрами `client_id`, `redirect_uri`, `scope`, `response_type=code`, `state`.
2. Користувач входить у провайдера та надає дозвіл.
3. Провайдер перенаправляє браузер на `/callback/<провайдер>` із параметрами `code` і `state`.
4. Застосунок перевіряє, що `state` збігається зі збереженим (захист від CSRF).
5. Сервер застосунку обмінює `code` на `access_token` запитом до token endpoint із `client_secret`. Секрет не потрапляє в браузер.
6. За `access_token` запитується userinfo (ім’я, email, аватар), дані зберігаються в сесії.
7. Кнопка «Вийти» (POST `/logout`) очищає сесію й перенаправляє на `/login`.

## Безпека

- Client Secret зберігається в змінних середовища, `.env` не потрапляє в git.
- Cookie сесії має прапорці `Secure`, `HttpOnly`, `SameSite=Lax`.
- Токен у сесії підписаний ключем застосунку, на сторінці показується лише його початок.
- Перевіряється параметр `state`, вихід виконується методом POST.
- Запитуються мінімальні права (scope): лише профіль та email.
