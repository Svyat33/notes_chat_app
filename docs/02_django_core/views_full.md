# Django Views — FBV та CBV

## Три болі, через які ти сюди прийшов

**Біль №1. View на 200 рядків.** Спочатку все було чесно: одна функція —
список нотаток. Потім у неї переїхав пошук, потім фільтр за тегами, потім
перевірка прав, потім «а давай ще статистику в контекст». Через пів року
цю функцію боїшся чіпати: у ній змішалися SQL, бізнес-правила й рендер,
і будь-яка правка ламає щось неочікуване в іншому кінці.

**Біль №2. П'ять копій одного коду.** List, Detail, Create, Update, Delete —
для кожної моделі. Відрізняються вони назвою моделі й двома рядками,
а решта — копіпаст. Змінив логіку в одному місці — забудь оновити
в чотирьох інших, і отримаєш п'ять трохи різних поведінок.

**Біль №3. Кожна view помирає по-своєму.** В одній view помилка — це
try/except із чесним 500. У другій — traceback прямо у відповідь,
«щоб легше дебажити». У третій — мовчазний return із порожньою сторінкою.
Користувач бачить три різні формати відмови, логів або немає, або вони
в трьох форматах, а єдиного місця, де помилки обробляються однаково,
у проєкті не існує. Ця глава — про view, у якій немає нічого зайвого:
ні кухні, ні копіпасту, ні власної обробки помилок.

---

## 1. Контракт View

View — це **Python callable** (функція або метод класу), що дотримується
одного контракту:

```
HttpRequest  →  [ callable ]  →  HttpResponse
```

Це весь контракт. Django не вимагає нічого більше.

```python
from django.http import HttpRequest, HttpResponse

def hello(request: HttpRequest) -> HttpResponse:
    return HttpResponse("Hello!")

from django.views import View

class HelloView(View):
    def get(self, request: HttpRequest) -> HttpResponse:
        return HttpResponse("Hello!")
```

Далі починається дисципліна, і вона важливіша за контракт. Найточніша
аналогія для view — **офіціант**. Офіціант приймає замовлення, перевіряє,
чи є у відвідувача право сидіти за цим столиком, передає замовлення
на кухню і приносить готову страву. Офіціант не готує. Якщо офіціант
починає готувати — у залі хаос, на кухні хаос, а клієнт чекає.

Тому view робить рівно три речі: (1) отримує запит і дістає з нього
параметри, (2) делегує роботу — читання в `selectors.py`, запис
у `services.py`, (3) повертає відповідь. Ні SQL, ні бізнес-правил,
ні стану між запитами. Коли view починає «готувати» — це біль №1,
ти вже знаєш, чим він закінчується.

---

## 2. Lifecycle запиту

Запит проходить такий шлях: браузер → middleware (CSRF, сесія, auth) →
URLconf → view → selector/service → БД → відповідь. Для GET це читання
і рендер, для POST — форма, валідація і redirect (чому redirect —
у розділі 3.2, це важливо).

URLconf — це диспетчер: він не виконує роботу, а знаходить, кому її віддати.

```python
# notes_project/urls.py  — головний роутер
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('notes_app.urls', namespace='notes_app')),
]

# notes_app/urls.py  — app-level роутер
from django.urls import path
from . import views

app_name = 'notes_app'

urlpatterns = [
    path('notes/',                 views.note_list,   name='note_list'),
    path('notes/new/',             views.note_create, name='note_create'),
    path('notes/<int:pk>/',        views.note_detail, name='note_detail'),
    path('notes/<int:pk>/edit/',   views.note_edit,   name='note_edit'),
    path('notes/<int:pk>/delete/', views.note_delete, name='note_delete'),
]
```

Пройди один запит ногами: `GET /notes/42/edit/`. Django відрізає порожній
префікс головного роутера, app-роутер збігається з `notes/<int:pk>/edit/`,
`42` перетворюється на `pk=42` — і викликається `note_edit(request, pk=42)`.
Не збіглося жодного патерну — 404, і це відповідь самого Django,
без твоєї участі.

---

## 3. FBV — Функціональні представлення

FBV — це проста Python-функція. Приймає `request`, повертає `HttpResponse`.
Все. Саме тому FBV читається зверху вниз, як рецепт, і саме тому з неї
починають.

### 3.1 Базова анатомія FBV

```python
# notes_app/views.py
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from .models import Note
from .forms import NoteForm, NoteSearchForm
from . import selectors, services


@login_required
def note_list(request):
    """
    GET /notes/  → список нотаток з фільтрами.
    Три кроки: параметри → selector → render.
    """
    # Query string — такий самий недовірений ввід, як POST. Тому параметри
    # йдуть через форму-валідатор, а не читаються руками з request.GET.
    filters = NoteSearchForm(request.GET)
    search = filters.cleaned_data.get('q', '') if filters.is_valid() else ''

    # Читання — тільки через selector. Прямий ORM у view — антипатерн
    # із розділу 10, і він завжди починається з «та це один запит, швидко».
    notes     = selectors.get_user_notes(request.user, search=search or None)
    notebooks = selectors.get_user_notebooks(request.user)
    tags      = selectors.get_user_tags(request.user)

    # QuerySet ще лінивий: SQL виконається під час рендеру шаблону.
    return render(request, 'notes_app/note_list.html', {
        'notes':     notes,
        'notebooks': notebooks,
        'tags':      tags,
        'search':    search,
    })
```

Тим, хто прийшов із FastAPI, це місце ріже око: де валідируюча модель
для параметрів? У Django її роль грає форма — і для GET-параметрів теж.
`request.GET.get('q')` без валідації — це той самий гріх, що
`request.POST['title']` без форми: типи не перевірені, сміття з URL
потрапляє прямо в selector. Форма тут не «про HTML», вона про кордон довіри.

### 3.2 GET/POST розгалуження та PRG патерн

Спочатку — чим view годує сервіс. Не розсипом полів у kwargs:

```python
# services.py: дані для створення — окремий об'єкт.
@dataclass
class NoteCreateData:
    title: str
    content: str = ''
    priority: int = 1
    tag_ids: list[int] = field(default_factory=list)

    @classmethod
    def from_form(cls, form):
        """Форма валідує; датаклас несе вже чисті дані далі."""
        cd = form.cleaned_data
        return cls(
            title=cd['title'],
            content=cd.get('content', ''),
            priority=cd.get('priority', 1),
            tag_ids=[t.id for t in cd.get('tags', [])],
        )
```

Чому не kwargs і чому не сама форма. Kwargs із полями — це розмазана
сигнатура: додав нотатці нове поле — переписуєш усі точки виклику сервісу.
Саму форму в сервіс тягнути теж не треба: сервісний шар почне залежати
від шару форм, а сервіс викликають ще й із команд, тестів і API.
Датаклас — це кордон: форма валідує, датаклас несе, сервіс працює.

```python
@login_required
def note_create(request):
    """
    GET  /notes/new/ → порожня форма
    POST /notes/new/ → обробити і зберегти

    PRG (Post / Redirect / Get): після успішного POST — завжди redirect.
    Інакше F5 у браузері повторить POST, і нотатка створиться вдруге.
    """
    if request.method == 'POST':
        form = NoteForm(request.POST, user=request.user)

        if form.is_valid():
            note = services.create_note(
                user=request.user,
                data=NoteCreateData.from_form(form),
            )
            messages.success(request, f'Нотатку "{note.title}" створено!')
            return redirect('notes_app:note_detail', pk=note.pk)
        # is_valid=False → падаємо до render нижче, форма покаже помилки

    else:
        form = NoteForm(user=request.user)

    return render(request, 'notes_app/note_form.html', {
        'form':   form,
        'action': 'Створити',
        'title':  'Нова нотатка',
    })
```

Запам'ятай цю форму функції тілом: GET — порожня форма, POST — зв'язана,
валідна — сервіс і redirect, невалідна — той самий render внизу.
Половина всіх FBV у світі — це вона з іншими іменами.

І так, `request.method == 'POST'` — порівняння з рядком, буквально.
Константи чи прапорця для цього в Django немає, і документація пише
саме так. У FastAPI питання не виникає, бо метод розрізає роутер —
окремий ендпоінт на кожен метод. FBV розгалужує руками, і це одна
з дрібних незручностей, за усунення яких CBV беруть свою плату (розділ 4).

### 3.3 get_object_or_404 та перевірка прав

Найважливіший рядок цього розділу — не про 404, а про `user=request.user`:

```python
@login_required
def note_edit(request, pk):
    # pk приходить із URL, тобто від користувача. Без фільтра за user
    # будь-хто залогінений редагує чужу нотатку, просто підібравши pk.
    # З фільтром чужий об'єкт просто «не існує» → чесний 404.
    note = get_object_or_404(Note, pk=pk, user=request.user)

    if request.method == 'POST':
        form = NoteForm(request.POST, instance=note, user=request.user)
        if form.is_valid():
            services.update_note(
                note,
                data=NoteCreateData.from_form(form),
            )
            return redirect('notes_app:note_detail', pk=note.pk)
    else:
        form = NoteForm(instance=note, user=request.user)

    return render(request, 'notes_app/note_form.html', {
        'form':   form,
        'note':   note,
        'action': 'Зберегти',
        'title':  f'Редагувати: {note.title}',
    })


@login_required
def note_delete(request, pk):
    """
    GET  /notes/42/delete/ → сторінка підтвердження
    POST /notes/42/delete/ → видалення → redirect

    Видалення — тільки POST. Браузери, боти й префетчери ходять
    за GET-посиланнями самі; GET-видалення одного дня спрацює без людини.
    """
    note = get_object_or_404(Note, pk=pk, user=request.user)

    if request.method == 'POST':
        title = note.title
        services.delete_note(note)
        messages.warning(request, f'Нотатку "{title}" видалено.')
        return redirect('notes_app:note_list')

    return render(request, 'notes_app/note_confirm_delete.html', {'note': note})
```

Уточнення про «тільки POST»: це правило HTML-світу, де форма фізично
вміє лише GET і POST. В API видалення робиться чесним методом DELETE —
у DRF це окремий метод view, і жоден POST там не потрібен.

### 3.4 Декоратори для FBV

```python
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST, require_http_methods

@login_required
def note_list(request): ...

# Тільки POST, решті методів — 405:
@login_required
@require_POST
def note_delete_api(request, pk):
    note = get_object_or_404(Note, pk=pk, user=request.user)
    services.delete_note(note)
    return redirect('notes_app:note_list')

@require_http_methods(["GET", "POST"])
def note_form_view(request): ...

# Конкретний дозвіл Django, а не просто «залогінений»:
@permission_required('notes_app.can_moderate')
def moderation_view(request): ...
```

---

## 4. CBV — Класові представлення

### 4.1 Навіщо CBV існують

Повернімося до болю №2. Подивись на ці три FBV чесно: вони ж однакові.

```python
def note_list(request):
    qs = Note.objects.filter(user=request.user)
    return render(request, 'note_list.html', {'notes': qs})

def note_detail(request, pk):
    note = get_object_or_404(Note, pk=pk, user=request.user)
    return render(request, 'note_detail.html', {'note': note})

def note_delete(request, pk):
    # user=request.user — обов'язково і тут: без нього видалити нотатку
    # зможе будь-хто залогінений, просто підібравши pk.
    note = get_object_or_404(Note, pk=pk, user=request.user)
    if request.method == 'POST':
        note.delete()
        return redirect('note_list')
    return render(request, 'confirm_delete.html', {'note': note})
```

CBV — це відповідь ООП на цю копіпасту: спільне виноситься в базовий клас,
відмінне лишається в нащадках, поведінка збирається з mixins. Відповідь
чесна, але не безкоштовна — ціну розберемо в розділі 9, спочатку механіка.

### 4.2 dispatch() — серце CBV

Коли запит приходить до CBV, Django викликає `dispatch()` — маршрутизатор
HTTP-методів усередині класу:

```
HTTP Request → as_view() → dispatch() → get() / post() / put() / delete()
```

```python
# Спрощена внутрішня реалізація View:
class View:
    http_method_names = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options']

    @classmethod
    def as_view(cls, **initkwargs):
        def view(request, *args, **kwargs):
            self = cls(**initkwargs)  # новий екземпляр на КОЖЕН запит
            self.setup(request, *args, **kwargs)
            return self.dispatch(request, *args, **kwargs)
        return view

    def dispatch(self, request, *args, **kwargs):
        method_name = request.method.lower()
        if method_name in self.http_method_names:
            handler = getattr(self, method_name, self.http_method_not_allowed)
        else:
            handler = self.http_method_not_allowed
        return handler(request, *args, **kwargs)
```

Два факти, які з цього випливають і які треба тримати в голові завжди.
Перший: екземпляр CBV живе один запит — `self` не можна використовувати
як сховище між запитами, це не синглтон. Другий: немає методу під
HTTP-метод — немає відповіді, Django поверне 405 сам.

### 4.3 FBV → CBV: порівняння

```python
# ─── FBV ─────────────────────────────────────────────────────────────
def note_list(request):
    if not request.user.is_authenticated:
        return redirect('/login/')
    if request.method == 'GET':
        notes = selectors.get_user_notes(request.user)
        return render(request, 'note_list.html', {'notes': notes})
    return HttpResponseNotAllowed(['GET'])


# ─── CBV (базовий View) ───────────────────────────────────────────────
from django.views import View
from django.contrib.auth.mixins import LoginRequiredMixin

class NoteListView(LoginRequiredMixin, View):
    template_name = 'note_list.html'

    def get(self, request):
        notes = selectors.get_user_notes(request.user)
        return render(request, self.template_name, {'notes': notes})
    # POST → 405 автоматично: методу post() просто немає.
    # Auth → LoginRequiredMixin: жодного if вручну.
```

### 4.4 as_view() — підключення до URL

```python
# urls.py
from django.urls import path
from .views import NoteListView, NoteDetailView

urlpatterns = [
    # FBV — передаємо функцію напряму:
    path('notes/', views.note_list, name='note_list'),

    # CBV — тільки через .as_view(), сам клас у path не кладуть:
    path('notes/', NoteListView.as_view(), name='note_list'),

    # as_view() приймає class attributes як kwargs — перевизначення
    # для одного конкретного URL, клас при цьому не чіпаємо:
    path('notes/', NoteListView.as_view(template_name='custom_list.html')),
]
```

### 4.5 Перевизначення class attributes

```python
class BaseUserView(LoginRequiredMixin, View):
    """Базовий клас для views, яким потрібна фільтрація за user."""
    model = None

    def get_queryset(self):
        return self.model.objects.filter(user=self.request.user)


class NoteListView(BaseUserView):
    model = Note
    template_name = 'note_list.html'

    def get_queryset(self):
        # Батьківський queryset + оптимізація саме для цього списку:
        return super().get_queryset().select_related('notebook').prefetch_related('tags')

    def get(self, request):
        return render(request, self.template_name, {'notes': self.get_queryset()})


class NotebookListView(BaseUserView):
    model = Notebook
    template_name = 'notebook_list.html'

    def get(self, request):
        return render(request, self.template_name, {'notebooks': self.get_queryset()})
```

Ось вона, вигода CBV у чистому вигляді: фільтр за user написаний один раз,
а не в кожній view. Запам'ятай це відчуття — у розділі 9 ми зважимо його
проти ціни.

---

## 5. Generic Views

Якщо CBV — це «збери view сам із деталей», то Generic Views — готові
вироби з заводу: Django вже написав List, Detail, Create, Update, Delete.
Твоя робота — не писати логіку, а налаштувати: модель, шаблон, queryset.

```mermaid
graph TD
    A[View] --> B["TemplateView<br>статична сторінка"]
    A --> C["ListView<br>список об'єктів"]
    A --> D["DetailView<br>один об'єкт"]
    A --> E["FormView<br>будь-яка форма"]
    E --> F["CreateView<br>створення через ModelForm"]
    E --> G["UpdateView<br>редагування через ModelForm"]
    A --> H["DeleteView<br>видалення"]

    classDef step     fill:#eceff1,stroke:#546e7a,stroke-width:1px;
    classDef decision fill:#e3f2fd,stroke:#1565c0,stroke-width:2px;
    classDef success  fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px;

    class A,B,C,D,H step;
    class E decision;
    class F,G success;
```

Це єдина діаграма глави, яка заробляє своє місце: ієрархію в голові
тримати важче, ніж на картинці.

### 5.1 ListView

```python
from django.views.generic import ListView
from django.contrib.auth.mixins import LoginRequiredMixin

class NoteListView(LoginRequiredMixin, ListView):
    model = Note
    template_name = 'notes_app/note_list.html'
    context_object_name = 'notes'           # ім'я у шаблоні (default: object_list)
    paginate_by = 20                         # пагінація — автоматично
    ordering = ['-is_pinned', '-updated_at']

    def get_queryset(self):
        """
        Default queryset — Model.objects.all(), тобто ЧУЖІ нотатки теж.
        Перевизначати get_queryset() у multi-user застосунку — не
        оптимізація, а обов'язок: фільтр за user і оптимізація запитів.
        """
        qs = Note.objects.filter(
            user=self.request.user,
            is_archived=False,
        ).select_related('notebook').prefetch_related('tags')

        search = self.request.GET.get('q')
        if search:
            qs = qs.filter(title__icontains=search)

        return qs

    def get_context_data(self, **kwargs):
        """Список уже в контексті від ListView; додаємо своє поруч."""
        context = super().get_context_data(**kwargs)
        context['notebooks'] = selectors.get_user_notebooks(self.request.user)
        context['tags']      = selectors.get_user_tags(self.request.user)
        context['search']    = self.request.GET.get('q', '')
        return context

# ListView сам: get_queryset() → контекст → пагінація (page_obj) → render.
```

### 5.2 DetailView

```python
from django.views.generic import DetailView

class NoteDetailView(LoginRequiredMixin, DetailView):
    model = Note
    template_name = 'notes_app/note_detail.html'
    context_object_name = 'note'

    def get_queryset(self):
        """Фільтр за user: чужа нотатка для DetailView просто не існує → 404."""
        return Note.objects.filter(
            user=self.request.user
        ).select_related('notebook', 'user').prefetch_related('tags', 'reminders')

# DetailView сам: pk з URL → get_queryset().get(pk=pk) → контекст → render.
```

### 5.3 CreateView

```python
from django.views.generic.edit import CreateView
from django.urls import reverse_lazy

class NoteCreateView(LoginRequiredMixin, CreateView):
    model = Note
    form_class = NoteForm
    template_name = 'notes_app/note_form.html'
    success_url = reverse_lazy('notes_app:note_list')

    def get_form_kwargs(self):
        """Нашій формі потрібен user (вона фільтрує поля за ним)."""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        # Створення йде через Service, а не form.save(): бізнес-правила
        # живуть у сервісі, інакше вони розмажуться по всіх точках входу.
        # Дані — датакласом, як у FBV (розділ 3.2), а не розсипом полів.
        note = services.create_note(
            user=self.request.user,
            data=NoteCreateData.from_form(form),
        )
        messages.success(self.request, f'Нотатку "{note.title}" створено!')
        return redirect('notes_app:note_detail', pk=note.pk)

    def form_invalid(self, form):
        messages.error(self.request, 'Виправ помилки у формі.')
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['action'] = 'Створити'
        context['title'] = 'Нова нотатка'
        return context

# CreateView сам: GET → порожня форма; POST → is_valid() →
# form_valid() / form_invalid(). Це той самий PRG, тільки не твоїми руками.
```

### 5.4 UpdateView

```python
from django.views.generic.edit import UpdateView

class NoteUpdateView(LoginRequiredMixin, UpdateView):
    model = Note
    form_class = NoteForm
    template_name = 'notes_app/note_form.html'

    def get_queryset(self):
        return Note.objects.filter(user=self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        services.update_note(
            self.object,
            data=NoteCreateData.from_form(form),
        )
        return redirect('notes_app:note_detail', pk=self.object.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['action'] = 'Зберегти'
        context['title'] = f'Редагувати: {self.object.title}'
        return context

# UpdateView ≈ CreateView, тільки об'єкт спочатку знаходиться за pk,
# а форма на GET приходить уже заповнена його даними.
```

### 5.5 DeleteView

```python
from django.views.generic.edit import DeleteView

class NoteDeleteView(LoginRequiredMixin, DeleteView):
    model = Note
    template_name = 'notes_app/note_confirm_delete.html'
    success_url = reverse_lazy('notes_app:note_list')

    def get_queryset(self):
        return Note.objects.filter(user=self.request.user)

    def form_valid(self, form):
        """Перевизначаємо заради Service і повідомлення користувачу."""
        title = self.object.title
        services.delete_note(self.object)
        messages.warning(self.request, f'Нотатку "{title}" видалено.')
        return redirect(self.success_url)

# DeleteView сам: GET → сторінка підтвердження; POST → видалення → redirect.
```

Зверни увагу, що відбувається в 5.3–5.5: щойно в проєкті є сервісний шар,
ти починаєш перевизначати `form_valid()` у кожному Generic — і «автоматика»
стискається до GET-обробки та пагінації. Це не вада коду вище. Це та сама
ціна, про яку поговоримо в розділі 9.

---

## 6. Mixins

Mixin — це клас, який дає **одну** поведінку і сам по собі view не є.
Поведінки комбінуються множинним успадкуванням: auth — окремо,
фільтрація — окремо, view — окремо.

### 6.1 Вбудовані auth mixins

```python
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)

# Не залогінений → redirect на login, після логіну — назад (?next=...):
class NoteListView(LoginRequiredMixin, ListView):
    login_url = '/accounts/login/'       # default: settings.LOGIN_URL
    redirect_field_name = 'next'
    model = Note
    ...


# Конкретний дозвіл, а не факт логіну:
class AdminNoteView(PermissionRequiredMixin, ListView):
    permission_required = 'notes_app.can_moderate'
    model = Note


# Довільна перевірка — твоя функція вирішує:
class OwnerOnlyNoteView(UserPassesTestMixin, DetailView):
    model = Note

    def test_func(self):
        """True → доступ є, False → 403."""
        note = self.get_object()
        return self.request.user == note.user
```

### 6.2 Правильний порядок MRO

```python
# ✅ Mixin ПЕРШИМ, Generic View — останнім:
class NoteListView(LoginRequiredMixin, ListView):
    ...

# ❌ Навпаки — зламаний MRO:
class NoteListView(ListView, LoginRequiredMixin):
    ...
```

Чому так: Python іде по MRO (C3-лінеаризація) зліва направо, і `dispatch()`
із `LoginRequiredMixin` має спрацювати **перед** `dispatch()` базового
`View`. Поставиш mixin другим — перевірка логіну просто не виконається,
без жодної помилки. Це той рідкісний баг, який мовчить.

### 6.3 Кастомний Mixin

```python
class UserQuerySetMixin:
    """
    Фільтрує queryset за поточним user.
    Підключається до будь-якого Generic View з get_queryset().
    """
    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)


# Один рядок у кожному view замість свого get_queryset() скрізь:
class NoteListView(LoginRequiredMixin, UserQuerySetMixin, ListView):
    model = Note

class NoteDetailView(LoginRequiredMixin, UserQuerySetMixin, DetailView):
    model = Note

class NoteDeleteView(LoginRequiredMixin, UserQuerySetMixin, DeleteView):
    model = Note
    success_url = reverse_lazy('notes_app:note_list')
```

Ось тут CBV-підхід справді гарний, і заперечувати це нема чого:
правило «тільки свої об'єкти» записане один раз і підключається рядком.

### 6.4 Обмеження: один Generic View parent

```python
# ❌ НЕ ПРАЦЮВАТИМЕ: два Generic Views в одному класі.
class BadView(ListView, CreateView):
    # get() одного і post() іншого конфліктують; MRO це не «вирішить»,
    # він просто вибере щось — і поведінка стане непередбачуваною.
    ...

# ✅ Окремі класи на окремі URL:
class NoteListView(LoginRequiredMixin, ListView): ...
class NoteCreateView(LoginRequiredMixin, CreateView): ...

# ✅ Або FBV, коли на одній сторінці і список, і форма створення:
@login_required
def note_list_and_create(request):
    notes = selectors.get_user_notes(request.user)
    form = NoteForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        services.create_note(
            user=request.user,
            data=NoteCreateData.from_form(form),
        )
        return redirect('notes_app:note_list')
    return render(request, 'note_list_create.html', {'notes': notes, 'form': form})
```

Другий варіант — не «відкат до примітиву». Це чесне визнання: сторінка
«список + форма» не є стандартним CRUD, і Generic під неї не заточені.

---

## 7. Форми у Views

### 7.1 FBV + Form — стандартний патерн

```mermaid
sequenceDiagram
    participant Browser
    participant FBV as FBV (note_create)
    participant Form as NoteForm
    participant Service as services.create_note

    Browser->>FBV: GET /notes/new/
    FBV->>Form: NoteForm(user=request.user)
    Form-->>FBV: порожня форма
    FBV->>Browser: render(form) → 200 HTML

    Browser->>FBV: POST /notes/new/ (дані форми)
    FBV->>Form: NoteForm(request.POST, user=request.user)
    FBV->>Form: form.is_valid()

    alt valid
        Form-->>FBV: True + cleaned_data
        FBV->>Service: create_note(user, title, ...)
        Service-->>FBV: Note object
        FBV->>Browser: redirect(note_detail, pk) → 302
    else invalid
        Form-->>FBV: False + form.errors
        FBV->>Browser: render(form with errors) → 200
    end
```

Ти цю діаграму вже бачив — у розділі 3.2, кодом. Вона тут одна на главу,
бо саме форма — те місце, де послідовність викликів важливіша за текст.

```python
# Та сама структура, що в 3.2, — вона і є стандартом:
@login_required
def note_create(request):
    if request.method == 'POST':
        form = NoteForm(request.POST, user=request.user)    # bound form
        if form.is_valid():
            note = services.create_note(
                user=request.user, data=NoteCreateData.from_form(form))
            return redirect('notes_app:note_detail', pk=note.pk)
    else:
        form = NoteForm(user=request.user)                  # unbound form

    return render(request, 'template.html', {'form': form})
```

### 7.2 FormView — CBV для будь-якої форми

```python
from django.views.generic.edit import FormView
from django.urls import reverse_lazy

class NoteCreateFormView(LoginRequiredMixin, FormView):
    template_name = 'notes_app/note_form.html'
    form_class = NoteForm
    success_url = reverse_lazy('notes_app:note_list')

    def get_form_kwargs(self):
        """Додаємо user у форму — вона фільтрує поля за ним."""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        services.create_note(
            user=self.request.user,
            data=NoteCreateData.from_form(form),
        )
        return super().form_valid(form)  # redirect на success_url
```

Механіка FormView — дзеркало FBV-патерну: GET → `get_form()` (unbound) →
контекст → render; POST → `get_form()` (bound) → `is_valid()` →
`form_valid()` / `form_invalid()`. Жодної магії: той самий PRG,
розкладений по методах класу.

### 7.3 FBV vs CBV для форм — порівняння

| | FBV | FormView | CreateView |
|---|---|---|---|
| GET форма | `form = Form()` → render | автоматично | автоматично |
| POST bind | `form = Form(POST)` | автоматично | автоматично |
| is_valid | `if form.is_valid()` | автоматично | автоматично |
| success redirect | `redirect(...)` | `success_url` | `success_url` |
| Гнучкість | максимальна | середня | мінімальна |
| Читабельність | явна | ОО-стиль | декларативна |

Читай таблицю знизу вгору: кожен крок до автоматики оплачується гнучкістю.
Питання не «що краще», а «скільки нестандартного в твоїй формі».

---

## 8. Декорування CBV

FBV декорується просто: `@decorator` над функцією. CBV — клас, і в нього
немає місця, куди декоратор «надіти», тому способів три.

### Спосіб 1: через URLconf (один екземпляр)

```python
# urls.py
from django.contrib.auth.decorators import login_required
from django.views.generic import TemplateView

urlpatterns = [
    # Декорується тільки цей URL, не весь клас:
    path('secret/', login_required(TemplateView.as_view(template_name='secret.html'))),
]
```

### Спосіб 2: method_decorator на dispatch (весь клас)

```python
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

@method_decorator(login_required, name='dispatch')
class ProtectedView(TemplateView):
    template_name = 'secret.html'

# Кілька декораторів — списком, виконуються зліва направо:
decorators = [never_cache, login_required]

@method_decorator(decorators, name='dispatch')
class ProtectedView(TemplateView):
    template_name = 'secret.html'

# Можна і на окремий метод, але це вже хірургія:
class NoteDetailView(DetailView):
    @method_decorator(login_required)
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
```

### Спосіб 3: LoginRequiredMixin (рекомендований для auth)

```python
from django.contrib.auth.mixins import LoginRequiredMixin

class NoteListView(LoginRequiredMixin, ListView):
    model = Note
    # Mixin перевизначає dispatch() сам — чистіше, ніж декоратор.
```

| Спосіб | Код | Коли використовувати |
|--------|-----|---------------------|
| URLconf decorator | `login_required(View.as_view())` | Швидко для одного URL |
| `@method_decorator` | `@method_decorator(dec, name='dispatch')` | Нестандартні декоратори (cache, vary_on) |
| Mixin | `LoginRequiredMixin` | Auth/permissions — завжди краще |

---

## 9. Вибір: FBV vs CBV

| Ситуація | Рекомендація |
|----------|-------------|
| CRUD зі стандартними шаблонами | Generic CBV |
| Кілька форм на одній сторінці | FBV |
| Потрібна спільна поведінка | CBV + Mixin |
| API endpoint (JSON) | FBV або DRF APIView |
| Навчання / читабельність | FBV |

Зверни увагу, чого в таблиці немає: «складної логіки». Її в цьому виборі
не існує як критерію. Логіки у view не має бути взагалі — ні в FBV,
ні в CBV; вона живе в services, і її складність однаково не view вирішувати.
Впливає тільки стандартність потоку та спільна поведінка.

А тепер вердикт автора, без «залежить від ситуації».

**Наш проєкт — повністю на FBV. Жодної CBV у `notes_app`.** І це
не випадковість і не «не встигли переписати». Причина — архітектура:
у нас читання живе в selectors, запис — у services, а view за дизайном
тонка. Generic CBV розраховані на іншу архітектуру, де view сама ходить
у модель через `get_queryset()` і `form.save()`. Щойно ти підключаєш
сервісний шар, ти перевизначаєш `form_valid()` у кожному класі, переписуєш
`get_queryset()` під selector — і за кілька ітерацій твій CBV перетворюється
на ту саму FBV, тільки розмазану по методах класу й ланцюжку `super()`.
Платиш за ООП повну ціну, а вигоду автоматики вже не отримуєш.

**Коли вердикт змінюється.** Якщо сервісного шару немає і не планується,
а застосунок — чесний CRUD (адмінки, внутрішні інструменти, довідники),
Generic CBV виграють: менше коду, пагінація з коробки, mixins для прав.
Там FBV — це писати руками те, що Django вже написав.

Правило для себе сформулюй так: **є сервісний шар — FBV; немає і CRUD
стандартний — Generic CBV; спільна поведінка без CRUD — CBV + Mixin.**
Все інше — смак, а смак у продакшені не аргумент.

---

## 10. Антипатерни

Почнемо з болю №3 — обробки помилок. Ось живий приклад із нашого ж
проєкту, яким він був до ревью:

```python
def group_chat(request, pk):
    # ...перевірка членства в групі...
    try:
        return render(request, 'notes_app/group_chat.html', {'group': group})
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        return HttpResponse(f"<pre>{tb}</pre>", status=500)
```

Сама ідея не злочинна: під час локальної розробки бачити трейс у браузері
зручно, для навчання — тим паче. Проблема не в трейсі, а в тому, що цей
код не знає, де він працює. У продакшені такий response віддає структуру
застосунку будь-кому, хто зуміє спровокувати помилку: шляхи файлів,
рядки коду, локальні змінні.

Мінімальний фікс — позначити, що це тільки для дебагу, і перевірити флаг:

```python
    except Exception:
        if settings.DEBUG:
            import traceback
            return HttpResponse(
                f"<pre>{traceback.format_exc()}</pre>", status=500)
        raise
```

Але це ліки, а не лікування: `if settings.DEBUG` у кожному except-блоці
проєкту розмножується копіпастом і гарантовано десь забудеться.
Правильний рівень — view взагалі не форматує помилки. Для очікуваних
ситуацій кидається свій виняток, а єдина точка обробки — middleware:

```python
# middleware.py
class ApiError(Exception):
    """Очікувана помилка застосунку: безпечно показати користувачу."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


class ExceptionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, ApiError):
            return JsonResponse(
                {'error': exception.message}, status=exception.status)
        logger.exception('Unhandled error on %s', request.path)
        if settings.DEBUG:
            return None  # None → Django покаже технічну сторінку сам
        return render(request, '500.html', status=500)
```

Тепер умова DEBUG існує в одному місці, а не в кожній view, а неочікувані
помилки йдуть у лог однаково з усього застосунку. Умова проста: view або
повертає відповідь, або кидає виняток. Форматувати відмову — не її робота.

Інші гріхи — без окремих історій, вони й так у кожного були:

| Антипатерн | Що не так | Виправлення |
|-----------|-----------|------------|
| ORM прямо у View | `Note.objects.filter(...)` у `views.py` | Перенести в `selectors.py` |
| Бізнес-логіка у View | `if note.priority > 3: note.is_pinned = True` | Перенести в `services.py` |
| Логіка у шаблоні | `{% if note.user.profile.settings.allow_pin %}` | Logic → View / Service |
| Fat View | 200+ рядків у view функції | Розбити на Selector + Service + форми |
| `.get()` без 404 | `Note.objects.get(pk=pk)` → 500 якщо нема | `get_object_or_404()` |
| DELETE через GET | `GET /notes/delete/?pk=5` | POST у HTML-формах; в API — чесний метод DELETE |
| `print()` в production | `print(request.POST)` | Django logging + Debug Toolbar |
| `request.POST[key]` в ORM | Прямо в `Note.objects.create(title=request.POST['title'])` | Через форму → `cleaned_data` |

Спільна ознака всіх восьми: кожен починається як «швидко, тільки тут,
тільки раз». Антипатерн — це не поганий код, це хороша швидка правка,
яку не прибрали вчасно.

---

## Висновки

Після цієї глави ти вмієш:

- написати FBV, яка робить три речі й не робить четвертої;
- застосувати PRG так, щоб F5 не плодив дублі;
- закрити чужий об'єкт фільтром за user і чесним 404;
- зібрати той самий CRUD на Generic CBV і сказати, чим за це заплачено;
- підключити auth mixin у правильному порядку MRO;
- і головне — вибрати FBV чи CBV під свою архітектуру, а не під моду.

---

## Швидка шпаргалка

```python
# === FBV шаблон ===
@login_required
def my_view(request, pk):
    obj = get_object_or_404(MyModel, pk=pk, user=request.user)

    if request.method == 'POST':
        form = MyForm(request.POST, instance=obj)
        if form.is_valid():
            services.update_my_object(obj, MyData.from_form(form))
            return redirect('my_app:detail', pk=obj.pk)
    else:
        form = MyForm(instance=obj)

    return render(request, 'template.html', {'form': form, 'obj': obj})


# === CBV (ListView) ===
class MyListView(LoginRequiredMixin, ListView):
    model = MyModel
    template_name = 'my_list.html'
    context_object_name = 'objects'
    paginate_by = 20

    def get_queryset(self):
        return MyModel.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['extra'] = 'data'
        return ctx


# === URL реєстрація ===
urlpatterns = [
    # FBV:
    path('',       views.my_view,            name='my_view'),
    # CBV:
    path('list/',  views.MyListView.as_view(), name='my_list'),
]
```

---

## Зв'язок з рештою документації

| Тема | Файл |
|------|------|
| Forms (Trust Boundary, Validation Pipeline) | [DJANGO_FORMS.md](../04_forms_and_validation/django_forms_full.md) |
| Services (бізнес-логіка, atomic, on_commit) | [DJANGO_SERVICES.md](../06_application_architecture/django_services_full.md) |
| Selectors (читання даних, N+1) | [DJANGO_SELECTORS.md](../06_application_architecture/django_selectors_full.md) |
| ORM: QuerySet, select_related, prefetch_related | [DJANGO_ORM_DEEP.md](../03_database_and_orm/django_orm_deep_full.md) |
| Практичний проект (notes_chat_app) | [notes_chat_app/README.md](../../README.md) |
