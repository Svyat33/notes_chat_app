# Django URL Routing

## Три болі, через які ти сюди прийшов

**Біль №1. Маршрут є, а Django каже 404.** Ти точно додав `path()` у список,
точно правильно написав адресу — а у відповідь Not Found. У дев'яти випадках
із десяти це не синтаксис, а порядок: якийсь динамічний маршрут вище
перехопив запит раніше, і до твого Django просто не дійшов.

**Біль №2. urls.py, який страшно чіпати.** Один файл на весь проєкт,
двісті маршрутів підряд, половина — мертві, але видалити страшно:
невідомо, що де ламається. Маршрути, як і код, треба ділити на модулі,
і в Django для цього є окремий механізм.

**Біль №3. Хардкод адрес.** У шаблонах і редіректах розкидані рядки
`'/notes/42/'`. Перейменував маршрут — і пішли шукати по всьому проєкту,
де ще живе стара адреса. Django дозволяє адресу не писати взагалі:
достатньо імені маршруту.

Ця глава — про те, як Django шукає, кому віддати запит, і як влаштувати
маршрути так, щоб усі три болі не виникали.

---

## 1. Механізм: перший збіг перемагає

Коли HTTP-запит досягає бекенду, Django не викликає «приблизно підходящу»
функцію. Він іде за суворим алгоритмом:

1. **ROOT_URLCONF.** Із налаштувань Django бере головний файл маршрутів —
   зазвичай `urls.py` на рівні проєкту.
2. **urlpatterns.** У ньому шукає змінну `urlpatterns` — звичайний список
   об'єктів `path()` або `re_path()`.
3. **Пошук зверху вниз.** Список читається суворо в порядку запису,
   і порівняння зупиняється на **першому** збігу. Не на найточнішому.
   На першому.
4. **Виклик View.** Знайдений маршрут отримує об'єкт `HttpRequest` і змінні,
   захоплені з URL.
5. **Resolver404.** Не збіглося нічого — виняток `Resolver404` і сторінка 404.

Ментальна модель одна на всю главу: **листоноша**. Він іде довгою вулицею
(твій `urlpatterns`) і порівнює адресу на конверті з номерами будинків.
Побачив будинок із потрібним номером — кинув лист і **припинив пошук**.
Він не йде до кінця вулиці перевіряти, чи немає там «кращого» будинку.
Звідси випливає головне практичне правило глави: **статичні маршрути —
вище, динамічні — нижче**. І друге, для дебагу: сторінка 404 у режимі
`DEBUG = True` показує точний список маршрутів, які Django перевірив,
у тому порядку, у якому перевіряв. Це не довідка, це трасування —
дивись у нього перш, ніж лізти в код.

---

## 2. include(): маршрути діляться на модулі

Для масштабування Django використовує `include()`: єдиний гігантський
список маршрутів розбивається на файли `urls.py` окремих застосунків.

Коли Django зустрічає `include()`, він **відрізає частину URL, яка вже
збіглася**, і передає залишок рядка у вкладений `urls.py` для подальшого
пошуку — листоноша зайшов у двір і далі шукає вже квартиру, а не будинок.

Архітектурний наслідок: застосунок не знає, де він підключений. `polls`
однаково працює і за `/polls/`, і за `/api/v1/polls/` — він обробляє лише
свій відрізок шляху. Саме це робить застосунки переносимими між проєктами.

```python
# Головний urls.py (рівень проєкту)
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    # Все, що починається з /users/, далі розбирає users_app:
    path('users/', include('users_app.urls')),
    # Той самий механізм — основа версіонування API:
    path('api/v1/', include('api_v1.urls')),
]
```

---

## 3. Path Converters: дані зі шляху

Динамічні URL передають дані у view через сам шлях. Конвертер захоплює
частину тексту, перетворює її на Python-тип і передає аргументом:

* `<int:id>` — ціле число: `/users/42/` → `id=42` (саме `int`, не рядок);
* `<slug:post_slug>` — літери, цифри, дефіси, підкреслення;
* `<str:username>` — будь-який рядок **до наступного слеша** (запам'ятай
  це обмеження, воно ще стрілить у вправі в кінці глави);
* `<uuid:pk>` — UUID, `<path:rest>` — решта шляху разом зі слешами.

```python
# urls.py (рівень застосунку)
from django.urls import path
from . import views

urlpatterns = [
    path('<int:id>/', views.user_profile, name='profile'),            # /users/42/
    path('<slug:username_slug>/', views.user_by_slug, name='profile_slug'),
]
```

```python
# views.py
from django.shortcuts import render, get_object_or_404
from .models import User

def user_profile(request, id):
    # id сюди прилетів уже числом — конвертер попрацював за тебе.
    user = get_object_or_404(User, pk=id)
    return render(request, 'profile.html', {'user': user})
```

Порядок у цьому списку — не косметика. Постав `<slug:username_slug>/`
вище статичного маршруту — і статичний перестане існувати: slug з'їсть
його адресу. Це біль №1 у чистому вигляді.

---

## 4. Query Strings: те, чого маршрутизатор не бачить

Все, що йде після `?`, диспетчер **повністю ігнорує**. Для нього
`/users/` і `/users/?id=42&sort=asc` — один і той самий маршрут.
Ці дані Django просто складає у словник `request.GET` — а далі це вже
твоя відповідальність, і тут є пастка, про яку треба сказати прямо.

Query string — недовірений ввід, як і тіло POST. Фраза «просто візьми
`request.GET.get('sort', 'asc')`» звучить невинно, доки sort не полетить
у `order_by()`: користувач підставить `?sort=invalid_column` — і отримає
500 замість списку. Тому правила ті самі, що для форм:

- значення, що йдуть в ORM, перевіряються за білим списком;
- набір фільтрів із типами й обмеженнями валідується формою —
  у Django це стандартний спосіб (детально — у главі про Views,
  розділ 3.1, і у главі про форми).

```python
def book_list(request):
    queryset = Book.objects.all()

    category_query = request.GET.get('category')
    if category_query:
        queryset = queryset.filter(category=category_query)

    # Сортування — тільки з білого списку. Все інше ігноруємо,
    # а не віддаємо в order_by() як є:
    sort_query = request.GET.get('sort', 'title')
    allowed_sort_fields = ['title', '-title', 'price', '-price']
    if sort_query in allowed_sort_fields:
        queryset = queryset.order_by(sort_query)

    return render(request, 'books/list.html', {'books': queryset})
```

QuerySet лінивий: фільтри накладаються ланцюгом, а SQL виконується один
раз — коли шаблон реально читає дані. У нашому проєкті така фільтрація
живе не у view, а в selectors (глава про Views, контракт офіціанта);
тут приклад навмисно плоский, щоб було видно сам механізм параметрів.

---

## 5. Named URLs: адресу не пишемо взагалі

Кожен маршрут у прикладах вище має `name=`. Це не підпис для краси:
ім'я — це спосіб ніколи не писати адресу руками.

```python
# views.py: redirect за іменем, а не за рядком адреси
return redirect('notes_app:note_detail', pk=note.pk)

# reverse(): отримати адресу за іменем
from django.urls import reverse
url = reverse('notes_app:note_detail', kwargs={'pk': 42})
# url == '/notes/42/'
```

```html
<!-- шаблон: та сама ідея -->
<a href="{% url 'notes_app:note_detail' pk=note.pk %}">{{ note.title }}</a>
<a href="{% url 'notes_app:note_create' %}">Нова нотатка</a>
```

Префікс `notes_app:` — це namespace, він приходить з `app_name` у файлі
маршрутів застосунку (див. наступний розділ). Навіщо він: два застосунки
спокійно мають маршрут `detail` кожен, і імена не конфліктують.

Вердикт автора тут короткий: **хардкод адреси в коді чи шаблоні — це борг
із відомим кредитором**. Перейменування маршруту — нормальна операція;
якщо вона вимагає grep по всьому проєкту, маршрути влаштовані неправильно.
Виняток один: зовнішні посилання (листи, документація), де живе чужий URL.

---

## 6. Реальний проєкт: notes_chat_app

### Головний router (`notes_project/urls.py`)

```python
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),  # login, logout, password
    path('', include('notes_app.urls', namespace='notes_app')),
]
```

### App router (`notes_app/urls.py`)

```python
app_name = 'notes_app'   # namespace для reverse()

urlpatterns = [
    path('', views.index, name='index'),

    # Notes CRUD
    path('notes/', views.note_list, name='note_list'),
    path('notes/new/', views.note_create, name='note_create'),    # ← ПЕРЕД <int:pk>!
    path('notes/<int:pk>/', views.note_detail, name='note_detail'),
    path('notes/<int:pk>/edit/', views.note_edit, name='note_edit'),
    path('notes/<int:pk>/delete/', views.note_delete, name='note_delete'),

    # Notebooks, Tags
    path('notebooks/', views.notebook_list, name='notebook_list'),
    path('tags/new/', views.tag_create, name='tag_create'),

    # Group chat
    path('groups/<int:pk>/chat/', views.group_chat, name='group_chat'),

    # Todos, Shopping
    path('todo/', views.todo_list_list, name='todo_list'),
    path('shopping/', views.shopping_list_list, name='shopping_list'),
]
```

Коментар «ПЕРЕД `<int:pk>`» — не прикраса. `notes/new/` стоїть вище
`notes/<int:pk>/` саме через правило першого збігу: тут, щоправда,
конвертер `int` слово `new` не з'їсть (не число), але звичка ставити
статику вище динаміки рятує там, де конвертер — `str` або `slug`.

### Debug: resolve()

```python
from django.urls import resolve

result = resolve('/notes/42/')
result.url_name   # 'note_detail'
result.namespace  # 'notes_app'
result.kwargs     # {'pk': 42}
result.func       # <function note_detail at 0x...>
```

`resolve()` — це листоноша навпаки: за адресою показує, який маршрут
спрацює і з якими аргументами. Коли «маршрут є, а 404» — починай звідси
і зі сторінки 404 у DEBUG-режимі, а не з перечитування urls.py очима.

---

## 7. Вправа на передбачення

Проаналізуй диспетчер:

```python
urlpatterns = [
    path('api/users/', views.all_users),               # 1
    path('api/<str:username>/', views.user_profile),   # 2
    path('api/users/active/', views.active_users),     # 3
]
```

**Запитання:** користувач надсилає запит на `/api/users/active/`.
Який view виконається і чому?

> **Відповідь:** виконається **маршрут №3** (`active_users`). Маршрут №1
> не збігається: шлях довший за патерн. Маршрут №2 теж не збігається:
> `<str:username>` захоплює все, **крім слеша**, тому `users/active`
> одним значенням `username` стати не може. Django доходить до №3.
>
> А пастка порядку тут інша: маршрут №2 перехоплює будь-який
> **односегментний** шлях. `/api/users/` збігається і з №1, і з №2 —
> виконається №1, бо стоїть вище. А якби статичний маршрут на кшталт
> `path('api/active/', ...)` стояв **після** №2, він був би недосяжний:
> `active` сприйнявся б як `username`. Статика — вище динаміки. Завжди.

---

## Чого ця глава свідомо не робить

Обробка POST-форм, патерн PRG і валідація живуть у своїх главах —
[Forms](../04_forms_and_validation/django_forms_full.md) і
[Views](views_full.md). Раніше тут лежав другий текст про GET/POST
і ModelForm, який повторював обидві: дві копії одного матеріалу
в одній книзі завжди розходяться, тому лишено одну — там, де їй місце.
Маршрутизатор відповідає рівно за одне: який код отримає запит.
Все, що відбувається далі, — не його робота.

---

## Висновки

Після цієї глави ти вмієш:

- пояснити, чому «маршрут є, а 404» — майже завжди порядок, а не синтаксис;
- розбити маршрути на модулі через `include()` і не боятися великого urls.py;
- передавати дані шляхом (converters) і query string, знаючи, де чиї ризики;
- не писати жодної адреси руками: `name=`, `reverse()`, `{% url %}`;
- дебажити маршрутизацію `resolve()` і DEBUG-сторінкою 404.

---

## У книзі

- [Request Lifecycle](request_lifecycle.md) — повний шлях запиту крізь Django
- [Views](views_full.md) — FBV, CBV, декоратори, антипатерни
- [Крок 1. Hello Django](../tutorials/01_hello_django/urls_and_views.md) — практика URL routing

## Офіційна документація

- [Django: URL dispatcher](https://docs.djangoproject.com/en/5.2/topics/http/urls/) — path(), re_path(), include()
- [Django: Reverse resolution of URLs](https://docs.djangoproject.com/en/5.2/topics/http/urls/#reverse-resolution-of-urls) — reverse(), {% url %}
- [Django: URL converters](https://docs.djangoproject.com/en/5.2/topics/http/urls/#path-converters) — int, str, slug, uuid, path
