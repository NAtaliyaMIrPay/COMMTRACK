from __future__ import annotations

import os
from typing import Any

DEFAULT_LOCALE = "en"
SUPPORTED_LOCALES = ("en", "ru")

# English source strings -> Russian translations.
# Missing keys fall back to English, so new UI text remains usable before it
# is translated.
RU: dict[str, str] = {
    "1 day": "1 день",
    "3 days": "3 дня",
    "7 days": "7 дней",
    "14 days": "14 дней",
    "30 days": "30 дней",
    "60 days": "60 дней",
    "90 days": "90 дней",
    "   Open YCH slots: {count}": "   Свободных YCH-слотов: {count}",
    "   Overdue: {count}": "   Просрочено: {count}",
    "   Today: {count}": "   Сегодня: {count}",
    "   Upcoming {days}: {count}": "   Ближайшие {days}: {count}",
    "  expected ": "  ожидается ",
    "  received ": "  получено ",
    "  remaining ": "  остаток ",
    " (archived)": " (архив)",
    " · {days} from creation": " · {days} от создания",
    "#{id} · {name} (archived)": "#{id} · {name} (архив)",
    "(copy)": "(скопировать)",
    "+ Client": "+ Заказчик",
    "+ Commission": "+ Коммишка",
    "+ Contact": "+ Контакт",
    "+ New": "+ Новый",
    "+ Project": "+ Проект",
    "+ Slot": "+ Слот",
    "5000 or 5000.50": "5000 или 5000,50",
    "A deadline time was provided without a date.": "Время дедлайна указано без даты.",
    "A non-open slot must have a client.": "Для несвободного слота нужно указать заказчика.",
    "A slot with this number already exists.": "Слот с таким номером уже существует.",
    "Accepted": "Принят",
    "Active orders and deadlines": "Активные заказы и дедлайны",
    "Active orders: {count}": "Активных заказов: {count}",
    "Add": "Добавить",
    "Add client": "Добавить заказчика",
    "Add commission": "Добавить коммишку",
    "Add contact": "Добавить контакт",
    "Add order": "Добавить заказ",
    "Add payment": "Оплата",
    "Add project": "Добавить проект",
    "Add slot": "Добавить слот",
    "Added slot #{slot} (order #{id}).": "Добавлен слот #{slot} (заказ #{id}).",
    "All statuses": "Все статусы",
    "All time": "за всё время",
    "All types": "Все типы",
    "Amount": "Сумма",
    "Amount cannot be negative.": "Сумма не может быть отрицательной.",
    "Amount is required.": "Сумма не указана.",
    "An open slot cannot have a deadline.": "У свободного слота не может быть дедлайна.",
    "Archive": "Архив",
    "Archive client {name}?": "Архивировать заказчика {name}?",
    "Archive order": "Архив",
    "Archive order #{id}?": "Архивировать заказ #{id}?",
    "Archive project": "Архив проекта",
    "Archive project {title}?": "Архивировать проект {title}?",
    "Archived": "Архив",
    "Auto": "Авто",
    "Backup": "Бэкап",
    "Backup created: {path}": "Резервная копия: {path}",
    "Backup path": "Путь к резервной копии",
    "Backup: {path}": "Резервная копия: {path}",
    "Bank transfer": "Банковский перевод",
    "Base price": "Базовая цена",
    "Base slot price": "Базовая цена слота",
    "Book the slot first.": "Сначала забронируйте слот.",
    "Book the slot first; an open slot has no deadline.": "Сначала забронируйте слот — у свободного "
    "слота дедлайна нет.",
    "Boosty": "Boosty",
    "COMMTRACK initialized.": "COMMTRACK инициализирован.",
    "COMMTRACK · help": "COMMTRACK · помощь",
    "CSV exported: {path}": "CSV экспортирован: {path}",
    "CSV — orders and payments": "CSV — заказы и оплаты",
    "Cancel": "Отмена",
    "Cancelled": "Отменён",
    "Cannot change the currency of an order that already has payments.": "Нельзя изменить валюту "
    "заказа, по которому уже "
    "есть оплаты.",
    "Cannot change the project currency while it has slots.": "Нельзя изменить валюту проекта, пока в "
    "нём есть слоты.",
    "Card": "Карта",
    "Cash": "Наличные",
    "Choose either a term or an exact date, not both.": "Выберите срок или точную дату, но не оба "
    "варианта.",
    "Client": "Заказчик",
    "Client #{id} created.": "Заказчик #{id} создан.",
    "Client #{id} not found.": "Заказчик #{id} не найден.",
    "Client #{id} updated.": "Заказчик #{id} обновлён.",
    "Client #{id} · {name}": "Заказчик #{id} · {name}",
    "Client ID or name": "ID или имя заказчика",
    "Client created and selected.": "Заказчик создан и выбран.",
    "Client details": "Заказчик",
    "Client name": "Имя заказчика",
    "Client name cannot be empty.": "Имя заказчика не может быть пустым.",
    "Client {value!r} not found.": "Заказчик {value!r} не найден.",
    "Client: {name}\n": "Заказчик: {name}\n",
    "Clients": "Заказчики",
    "Clipboard is unavailable.": "Буфер обмена недоступен.",
    "Close": "Закрыть",
    "Closed": "Набор закрыт",
    "Comment": "Комментарий",
    "Commission": "Коммишка",
    "Commissions": "Коммишки",
    "Commissions · YCH · Deadlines · Earnings": "Коммишки · YCH · Дедлайны · Заработок",
    "Config: {path}": "Конфиг: {path}",
    "Confirm": "Подтверждение",
    "Contact": "Контакт",
    "Contact #{id} added.": "Контакт #{id} добавлен.",
    "Contact #{id} deleted.": "Контакт #{id} удалён.",
    "Contact #{id} not found.": "Контакт #{id} не найден.",
    "Contact ID": "ID контакта",
    "Contact opened: {platform}.": "Открыт контакт {platform}.",
    "Contacts": "Контакты",
    "Contacts of the client": "Контакты заказчика",
    "Copy": "Копировать",
    "Could not determine the order creation date.": "Не удалось определить дату создания заказа.",
    "Could not open the contact.": "Не удалось открыть контакт.",
    "Could not parse amount: {value!r}": "Не удалось разобрать сумму: {value!r}",
    "Could not parse date: {value!r}. Use YYYY-MM-DD, DD.MM.YYYY or today/+7d.": "Не удалось "
    "разобрать дату: "
    "{value!r}. "
    "Используйте "
    "YYYY-MM-DD, "
    "DD.MM.YYYY или "
    "today/+7d.",
    "Could not parse time: {value!r}. Use HH:MM.": "Не удалось разобрать время: {value!r}. "
    "Используйте HH:MM.",
    "Create slots immediately": "Создать слоты сразу",
    "Created YCH project #{id}.": "Создан YCH-проект #{id}.",
    "Created commission #{id}.": "Создана коммишка #{id}.",
    "Crypto": "Криптовалюта",
    "Currency": "Валюта",
    "Custom term": "Свой срок",
    "Dashboard": "Дашборд",
    "Data refreshed.": "Данные обновлены.",
    "Database error:": "Ошибка базы данных:",
    "Database: {path}": "База: {path}",
    "Date": "Дата",
    "Date is required.": "Дата не указана.",
    "Days": "Дней",
    "Deadline": "Дедлайн",
    "Deadline from creation": "Срок от добавления",
    "Deadline of order #{id}": "Дедлайн заказа #{id}",
    "Deadline of order #{id} updated.": "Дедлайн заказа #{id} обновлён.",
    "Deadline time must use HH:MM format.": "Время дедлайна должно быть в формате HH:MM.",
    "Deadline within the next N days": "Дедлайн в ближайшие N дней",
    "Deadline: appears after booking\n": "Дедлайн: появится после бронирования\n",
    "Deadline: {value}": "Дедлайн: {value}",
    "Deadline: —\n": "Дедлайн: —\n",
    "Default currency: {currency}": "Валюта по умолчанию: {currency}",
    "Default term": "Срок по умолчанию",
    "Delete": "Удалить",
    "Delete contact": "Удалить контакт",
    "Delete contact {platform}?": "Удалить контакт {platform}?",
    "Delete order": "Удалить заказ",
    "Delete order #{id} and all its payments?": "Удалить заказ #{id} и все его оплаты?",
    "Delete payment": "Удалить оплату",
    "Delete payment {amount}?": "Удалить оплату {amount}?",
    "Delivered": "Выдан",
    "Description": "Описание",
    "Description: {value}\n": "Описание: {value}\n",
    "Discord username copied.": "Discord username скопирован.",
    "Discord username or ID": "Discord username или ID",
    "Done": "Готов",
    "Done.": "Готово.",
    "Due soon days": "Дней до дедлайна",
    "Due today: {count}.": "Дедлайн сегодня: {count}.",
    "Earnings": "Заработок",
    "Edit": "Изменить",
    "Edit YCH project": "Изменить YCH-проект",
    "Edit client": "Изменить заказчика",
    "Edit commission": "Изменить коммишку",
    "Edit contact": "Изменить контакт",
    "Edit order": "Изменить заказ",
    "Edit payment": "Изменить оплату",
    "Edit project": "Изменить проект",
    "Edit slot": "Изменить слот",
    "Enter a Telegram username.": "Укажите Telegram username.",
    "Enter a date": "Укажите дату",
    "Enter a username or URL.": "Укажите username или ссылку.",
    "Enter a whole number of days": "Укажите целое число дней",
    "Enter a whole number of days.": "Укажите целое число дней.",
    "Enter an export path.": "Укажите путь для экспорта.",
    "Enter the YCH project title.": "Укажите название YCH-проекта.",
    "Enter the client name.": "Укажите имя заказчика.",
    "Enter the deadline date.": "Укажите дату дедлайна.",
    "Enter the order title.": "Укажите название заказа.",
    "Error:": "Ошибка:",
    "Exact date": "Точная дата",
    "Exact date/time or '-' to clear": "Точная дата/время или '-' для очистки",
    "Exact deadline or '-' to clear": "Точный дедлайн или '-' для очистки",
    "Exact deadline: 2026-12-05 or 2026-12-05 18:00": "Точный дедлайн: 2026-12-05 или 2026-12-05 "
    "18:00",
    "Exact slot deadline: 2026-12-05 or 2026-12-05 18:00": "Точный дедлайн слота: 2026-12-05 или "
    "2026-12-05 18:00",
    "Expected": "Ожидается",
    "Export": "Экспорт",
    "Export data": "Экспорт данных",
    "File or directory": "Файл или папка",
    "For CSV, specify a directory; orders.csv and payments.csv will be created.": "Для CSV можно "
    "указать папку — "
    "будут созданы "
    "orders.csv и "
    "payments.csv.",
    "For example, YCH Autumn": "Например, YCH Autumn",
    "For example, character portrait": "Например, портрет персонажа",
    "Format": "Формат",
    "Format must be json or csv.": "Формат должен быть json или csv.",
    "Free": "Свободные",
    "Help": "Помощь",
    "In progress": "В работе",
    "In review": "На проверке",
    "Inquiry": "Запрос",
    "Invalid Discord username or ID.": "Некорректный Discord username или ID.",
    "Invalid Telegram username.": "Некорректный Telegram username.",
    "Invalid YCH project status.": "Недопустимый статус YCH-проекта.",
    "Invalid currency code: {value!r}. Expected e.g. RUB or USD.": "Некорректный код валюты: "
    "{value!r}. Ожидается, например, "
    "RUB или USD.",
    "Invalid status {status!r}. Available: {allowed}.": "Недопустимый статус {status!r}. Доступны: "
    "{allowed}.",
    "JSON exported: {path}": "JSON экспортирован: {path}",
    "JSON output": "JSON-вывод",
    "JSON — full export": "JSON — полный экспорт",
    "Ko-fi": "Ko-fi",
    "Language": "Язык",
    "Language changes take effect after restart.": "Изменения языка вступят в силу после перезапуска.",
    "Main actions\n  a — add in the current section\n  r — refresh data\n  ? — this help\n  q — quit\n  Ctrl+S — settings\n  Ctrl+E — export\n\nTables\n  Enter or the Open button — order/client details\n  Details provide contacts, payments, status, and deadline actions.\n\nClients\n  In commission and YCH-slot forms, the + New button creates a client\n  without leaving the form and selects it immediately.\n  TG/DS in table rows open the contact when available.\n\nContacts\n  Telegram opens in the browser.\n  Discord with a numeric ID opens in the browser; otherwise the username is copied.\n\nDeadlines\n  Overdue deadlines are red; today's are yellow.\n  Set a term from the creation date or an exact date.\n  An open YCH slot gets a deadline after booking.": "Основные "
    "действия\n"
    "  "
    "a "
    "— "
    "добавить "
    "в "
    "текущем "
    "разделе\n"
    "  "
    "r "
    "— "
    "обновить "
    "данные\n"
    "  "
    "? "
    "— "
    "эта "
    "справка\n"
    "  "
    "q "
    "— "
    "выйти\n"
    "  "
    "Ctrl+S "
    "— "
    "настройки\n"
    "  "
    "Ctrl+E "
    "— "
    "экспорт\n"
    "\n"
    "Таблицы\n"
    "  "
    "Enter "
    "или "
    "кнопка "
    "«Открыть» "
    "— "
    "карточка "
    "заказа/клиента\n"
    "  "
    "В "
    "карточке "
    "доступны "
    "контакты, "
    "оплаты, "
    "смена "
    "статуса "
    "и "
    "дедлайна.\n"
    "\n"
    "Заказчики\n"
    "  "
    "В "
    "форме "
    "заказа "
    "и "
    "YCH-слота "
    "кнопка "
    "«+ "
    "Новый» "
    "создаёт "
    "заказчика\n"
    "  "
    "без "
    "выхода "
    "из "
    "формы "
    "и "
    "сразу "
    "выбирает "
    "его.\n"
    "  "
    "В "
    "строках "
    "таблиц "
    "TG/DS "
    "открывают "
    "контакт, "
    "если "
    "он "
    "есть.\n"
    "\n"
    "Контакты\n"
    "  "
    "Telegram "
    "открывается "
    "в "
    "браузере.\n"
    "  "
    "Discord "
    "с "
    "числовым "
    "ID "
    "открывается "
    "в "
    "браузере, "
    "иначе "
    "username "
    "копируется.\n"
    "\n"
    "Дедлайны\n"
    "  "
    "Просроченные "
    "подсвечены "
    "красным, "
    "сегодняшние "
    "— "
    "жёлтым.\n"
    "  "
    "Срок "
    "можно "
    "выбрать "
    "от "
    "даты "
    "создания "
    "или "
    "задать "
    "точной "
    "датой.\n"
    "  "
    "У "
    "свободного "
    "YCH-слота "
    "дедлайн "
    "появляется "
    "после "
    "бронирования.",
    "Make primary": "Сделать основным",
    "Method": "Способ",
    "Month YYYY-MM": "Месяц YYYY-MM",
    "Month must use YYYY-MM format, e.g. 2026-11.": "Месяц должен быть в формате YYYY-MM, например "
    "2026-11.",
    "Multiple clients found: {clients}. Specify an ID.": "Найдено несколько заказчиков: {clients}. "
    "Укажите ID.",
    "Name": "Имя",
    "Name or handle": "Имя или ник",
    "New": "Новый",
    "New YCH project": "Новый YCH-проект",
    "New client": "Новый заказчик",
    "New commission": "Новая коммишка",
    "New contact": "Новый контакт",
    "New payment": "Новая оплата",
    "New set of parameters": "Новый набор параметров",
    "New slot": "Новый слот",
    "New status": "Новый статус",
    "Next": "Следующий",
    "No": "Нет",
    "No active deadlines": "Активных дедлайнов нет.",
    "No changes specified.": "Не указано ни одного изменения.",
    "No client": "— без заказчика —",
    "No client selected": "Заказчик не выбран",
    "No clients yet": "Заказчиков нет.",
    "No contacts yet": "Контактов нет.",
    "No data for this period": "Данных за этот период нет.",
    "No deadline": "Без дедлайна",
    "No money yet": "Денег пока нет.",
    "No money yet.": "Денег пока нет.",
    "No notes": "Без заметок",
    "No orders yet": "Заказов нет.",
    "No overdue or upcoming deadlines.": "Просроченных и ближайших дедлайнов нет.",
    "No payments yet": "Оплат пока нет.",
    "No project selected.": "Проект не выбран.",
    "No projects yet": "YCH-проектов нет.",
    "No term": "без срока",
    "Note": "Заметка",
    "Notes": "Заметки",
    "Notes: {value}\n": "Заметки: {value}\n",
    "Notifications": "Уведомления",
    "Number of slots": "Количество слотов",
    "Number of slots must be a number.": "Количество слотов должно быть числом.",
    "Only Telegram and Discord are supported.": "Поддерживаются только Telegram и Discord.",
    "Only YCH orders have a slot number.": "Номер слота есть только у YCH.",
    "Only overdue": "Только просроченные",
    "Open": "Открыть",
    "Open YCH slots: {count}": "Свободных YCH-слотов: {count}",
    "Open contact": "Открыть контакт",
    "Open for applications": "Набор открыт",
    "Open order": "Открыть заказ",
    "Open slot": "Свободен",
    "Optional": "Необязательно",
    "Order": "Заказ",
    "Order #{id} not found.": "Заказ #{id} не найден.",
    "Order #{id} updated.": "Заказ #{id} обновлён.",
    "Order ID": "ID заказа",
    "Order currency": "Валюта заказа",
    "Order deadline": "Дедлайн заказа",
    "Order details": "Заказ",
    "Order status": "Статус заказа",
    "Order title": "Название заказа",
    "Order title cannot be empty.": "Название заказа не может быть пустым.",
    "Order type must be commission or ych.": "Тип заказа должен быть commission или ych.",
    "Orders": "Заказы",
    "Other": "Другое",
    "Overdue": "Просрочено",
    "Overdue orders: {count}. Press r to refresh.": "Просрочено заказов: {count}. Нажмите r для "
    "обновления.",
    "Overdue: {count}": "Просрочено: {count}",
    "Overpaid": "Переплата",
    "Paid": "Оплачено",
    "Paid: {paid} · remaining: {remaining}": "Оплачено: {paid} · остаток: {remaining}",
    "Paid: {value}\n": "Оплачено: {value}\n",
    "Parameter key=value": "Параметр key=value",
    "Parameter must use key=value format: {line!r}": "Параметр должен быть в формате key=value: "
    "{line!r}",
    "Parameter name cannot be empty.": "Название параметра не может быть пустым.",
    "Parameters": "Параметры",
    "Parameters:\n": "Параметры:\n",
    "Partial": "Частично",
    "Path": "Путь",
    "PayPal": "PayPal",
    "Payment": "Оплата",
    "Payment #{id} not found.": "Оплата #{id} не найдена.",
    "Payment added to order #{id}.": "Оплата добавлена к заказу #{id}.",
    "Payment amount": "Сумма оплаты",
    "Payment amount must be greater than zero.": "Сумма оплаты должна быть больше нуля.",
    "Payment date": "Дата оплаты",
    "Payment date must use YYYY-MM-DD format.": "Дата оплаты должна быть в формате YYYY-MM-DD.",
    "Payment method": "Способ оплаты",
    "Payment method must be one of: {methods}": "Способ оплаты должен быть одним из: {methods}",
    "Payment: {value}\n": "Оплата: {value}\n",
    "Payments": "Оплаты",
    "Payments for the period": "Оплаты за период",
    "Platform": "Платформа",
    "Price": "Цена",
    "Price cannot be negative.": "Цена не может быть отрицательной.",
    "Price, e.g. 5000 or 5000.50": "Цена, например 5000 или 5000,50",
    "Price: {value}\n": "Цена: {value}\n",
    "Primary": "Основной",
    "Profile URL": "Ссылка на профиль",
    "Project": "Проект",
    "Project currency": "Валюта проекта",
    "Project status": "Статус",
    "Project: {project} · slot {number}\n": "Проект: {project} · слот {number}\n",
    "Quit": "Выход",
    "Received": "Получено",
    "Received in {month}": "Получено в {month}",
    "Received in {month}: ": "Получено в {month}: ",
    "Refresh": "Обновить",
    "Remaining": "Остаток",
    "Remaining: {value}\n": "Остаток: {value}\n",
    "Reserved": "Забронирован",
    "Restore from archive": "Вернуть из архива",
    "Restore order": "Вернуть из архива",
    "Restore project": "Вернуть проект",
    "Russian": "Русский",
    "Save": "Сохранить",
    "Search": "Поиск",
    "Search by name": "Поиск по имени",
    "Search by name, Enter": "Поиск по имени, Enter",
    "Search by title": "Поиск по названию",
    "Search by title/client": "Поиск по названию/заказчику",
    "Search by title/client, Enter": "Поиск по названию/заказчику, Enter",
    "Select a client first.": "Сначала выберите заказчика.",
    "Select a client.": "Выберите заказчика.",
    "Select a contact in the table.": "Выберите контакт в таблице.",
    "Select a payment in the table.": "Выберите оплату в таблице.",
    "Select a project first.": "Сначала выберите YCH-проект.",
    "Select a project.": "Выберите YCH-проект.",
    "Select an order in the table.": "Выберите заказ в таблице.",
    "Selected client contacts": "Контакты выбранного заказчика",
    "Selected project slots": "Слоты выбранного проекта",
    "Send notify-send": "Отправить notify-send",
    "Set deadline": "Дедлайн",
    "Set status": "Статус",
    "Settings": "Настройки",
    "Show": "Показать",
    "Show archive": "Показать архив",
    "Show archived": "Показывать архив",
    "Show first": "Показывать первым",
    "Show reminders": "Показывать напоминания",
    "Slot": "Слот",
    "Slot #{number} already exists.": "Слот #{number} уже существует.",
    "Slot number": "Номер слота",
    "Slot number; the next one by default": "Номер слота; по умолчанию следующий",
    "Slot price": "Цена слота",
    "Slot status": "Статус слота",
    "Slot title": "Название слота",
    "Slots": "Слоты",
    "Slots created / requested": "Создано / заявлено",
    "Specify a date or a number of days.": "Укажите дату или срок в днях.",
    "Start date": "Дата начала",
    "Status": "Статус",
    "Status of order #{id}": "Статус заказа #{id}",
    "Status of order #{id} changed.": "Статус заказа #{id} изменён.",
    "Status or several comma-separated values": "Статус или несколько через запятую",
    "Status: {status}\n": "Статус: {status}\n",
    "Term cannot be negative.": "Срок не может быть отрицательным.",
    "Term cannot exceed 3650 days.": "Срок не может быть больше 3650 дней.",
    "Term in days from order creation": "Срок в днях от даты создания заказа",
    "Term in days from slot creation": "Срок в днях от даты создания слота",
    "Term is required.": "Срок не указан.",
    "Term must be a whole number of days.": "Срок должен быть целым числом дней.",
    "The YCH slot currency must match the project currency.": "Валюта YCH-слота должна совпадать с "
    "валютой проекта.",
    "The client has no contacts.": "У клиента нет контактов.",
    "The client has no orders.": "У клиента нет заказов.",
    "The database was created by a newer COMMTRACK version (schema {version}).": "База создана более "
    "новой версией "
    "COMMTRACK (schema "
    "{version}).",
    "The day horizon cannot be negative.": "Горизонт дней не может быть отрицательным.",
    "The day horizon must be a number.": "Горизонт дней должен быть числом.",
    "The deadline appears after booking.": "Дедлайн появится после бронирования.",
    "The default term must be a number of days.": "Срок по умолчанию должен быть числом дней.",
    "The number of slots cannot be negative.": "Количество слотов не может быть отрицательным.",
    "The slot number must be a number.": "Номер слота должен быть числом.",
    "The slot number must be positive.": "Номер слота должен быть положительным.",
    "The username will be copied.": "Username будет скопирован.",
    "Theme": "Тема",
    "Time": "Время",
    "Title": "Название",
    "Today": "Сегодня",
    "Today: {count}": "Сегодня: {count}",
    "Type": "Тип",
    "URL": "Ссылка",
    "URL must start with http:// or https://.": "Ссылка должна начинаться с http:// или https://.",
    "Unknown payment method.": "Неизвестный способ оплаты.",
    "Unknown sort: {sort}": "Неизвестная сортировка: {sort}",
    "Unknown status: {status}": "Неизвестный статус: {status}",
    "Unpaid": "Не оплачено",
    "Upcoming": "Ближайшие",
    "Upcoming {days}.": "Ближайшие {days}.",
    "Upcoming {days}: {count}": "Ближайшие {days}: {count}",
    "Upcoming {days}: {count}.": "Ближайшие {days}: {count}.",
    "Username copied.": "Username скопирован.",
    "Username, ID, or URL": "Username, ID или ссылка",
    "Waiting for client": "Ждёт заказчика",
    "YCH project #{id} archived.": "YCH-проект #{id} отправлен в архив.",
    "YCH project #{id} not found.": "YCH-проект #{id} не найден.",
    "YCH project #{id} restored.": "YCH-проект #{id} возвращён из архива.",
    "YCH project ID": "ID YCH-проекта",
    "YCH project title": "Название YCH-проекта",
    "YCH project title cannot be empty.": "Название YCH-проекта не может быть пустым.",
    "YCH projects": "YCH-проекты",
    "Yes": "Да",
    "alice or 123456789": "alice или 123456789",
    "all clear": "всё спокойно",
    "already in the past": "уже в прошлом",
    "copied": "скопирован",
    "from creation": "от создания",
    "in {days}": "через {days}",
    "json or csv": "json или csv",
    "notify-send was not found; the message was printed to the terminal.": "notify-send не найден; "
    "сообщение выведено в "
    "терминал.",
    "overdue": "просрочен",
    "size=A4\nNSFW=no\nedits=2": "размер=A4\nNSFW=нет\nправки=2",
    "size=A4\\nNSFW=no\\nedits=2": "размер=A4\\nNSFW=нет\\nправки=2",
    "slot": "слот",
    "telegram or discord": "telegram или discord",
    "today": "сегодня",
    "upcoming": "ближайшие",
    "username or ID": "username или ID",
    "yes": "да",
    "{days} from creation": "{days} от создания",
    "{orders} ({paid} paid)": "{orders} ({paid} оплачено)",
    "{project} · slot {number}": "{project} · слот {number}",
    "{title} · expected {expected} · received {received} · remaining {remaining}": "{title} · "
    "ожидается "
    "{expected} · "
    "получено "
    "{received} · "
    "остаток "
    "{remaining}",
    "{title} — slot N": "{title} — слот N",
    "{title} — slot {number}": "{title} — слот {number}",
}


def normalize_locale(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower().replace("_", "-")
    if not normalized or normalized == "auto":
        return None
    if normalized.startswith("ru"):
        return "ru"
    if normalized.startswith("en"):
        return "en"
    return None


def detect_locale() -> str:
    for name in ("COMMTRACK_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        locale = normalize_locale(os.environ.get(name))
        if locale:
            return locale
    return DEFAULT_LOCALE


def resolve_locale(preference: str | None = None) -> str:
    return normalize_locale(preference) or detect_locale()


_current_locale = detect_locale()


def set_locale(locale: str | None = None) -> str:
    global _current_locale
    _current_locale = resolve_locale(locale)
    return _current_locale


def get_locale() -> str:
    return _current_locale


def tr(text: str, /, **kwargs: Any) -> str:
    translated = RU.get(text, text) if _current_locale == "ru" else text
    if kwargs:
        try:
            return translated.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return translated
    return translated


def plural_days(days: int) -> str:
    value = abs(int(days))
    if _current_locale == "ru":
        if value % 10 == 1 and value % 100 != 11:
            word = "день"
        elif 2 <= value % 10 <= 4 and not 12 <= value % 100 <= 14:
            word = "дня"
        else:
            word = "дней"
    else:
        word = "day" if value == 1 else "days"
    return f"{days} {word}"


def days_phrase(days: int) -> str:
    return tr("{days} from creation", days=plural_days(days))
