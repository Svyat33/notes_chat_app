"""
test_item_permissions.py — права доступу до айтемів списків (TodoItem, ShopItem).

Тут два види тестів, і різниця між ними — суть цього файлу:

1. Тести без префікса `test_demonstrates_` — це контракт безпеки, який
   працює вже зараз: чужий користувач не може ані тогглити, ані видаляти
   айтеми чужого списку. Вони зелені й мають лишатись зеленими.

2. Тести `test_demonstrates_*` — це зафіксовані поломки моделі прав.
   Вони СВІДОМО падають на поточному коді й показують невідповідності:

   - Користувач, якому список розшарили, може ДОДАВАТИ айтеми і ТОГГЛИТИ
     їх, але НЕ може видаляти (delete-view фільтрує тільки власника,
     toggle/add — власника або shared). Одна й та сама роль має три
     різні відповіді від трьох view.
   - Учасник групи бачить груповий список покупок у своєму списку
     (get_user_shopping_lists включає групові), але тоггл айтема такого
     списку дає йому 404: toggle-view знає тільки власника і shared_with,
     про групу не знає нічого.

   Поки модель прав не вирівняна (єдине правило «хто такий collaborator»
   в одному місці, а не по шматочку в кожній view), ці тести червоні —
   і це чесно. Фікс прав — окремий крок після рішення, яка роль що може.
"""

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from notes_app.models import ShopItem, ShoppingList, TodoItem, TodoList


class ItemPermissionsBase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="pass123")
        self.shared = User.objects.create_user("shared", password="pass123")
        self.stranger = User.objects.create_user("stranger", password="pass123")

        self.todo = TodoList.objects.create(user=self.owner, title="Справи")
        self.todo.shared_with.add(self.shared)
        self.todo_item = TodoItem.objects.create(todo_list=self.todo, text="Молоко")

        self.shop = ShoppingList.objects.create(user=self.owner, title="Покупки")
        self.shop.shared_with.add(self.shared)
        self.shop_item = ShopItem.objects.create(shopping_list=self.shop, name="Хліб")


class StrangerHasNoAccessTest(ItemPermissionsBase):
    """Контракт безпеки: сторонній не чіпає чужі айтеми взагалі."""

    def test_stranger_cannot_toggle_todo_item(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(
            reverse("notes_app:todo_item_toggle", args=[self.todo_item.pk])
        )
        self.assertEqual(resp.status_code, 404)
        self.todo_item.refresh_from_db()
        self.assertFalse(self.todo_item.is_done)

    def test_stranger_cannot_delete_todo_item(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(
            reverse("notes_app:todo_item_delete", args=[self.todo_item.pk])
        )
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(TodoItem.objects.filter(pk=self.todo_item.pk).exists())

    def test_stranger_cannot_toggle_shop_item(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(
            reverse("notes_app:shop_item_toggle", args=[self.shop_item.pk])
        )
        self.assertEqual(resp.status_code, 404)
        self.shop_item.refresh_from_db()
        self.assertFalse(self.shop_item.is_purchased)

    def test_stranger_cannot_delete_shop_item(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(
            reverse("notes_app:shop_item_delete", args=[self.shop_item.pk])
        )
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(ShopItem.objects.filter(pk=self.shop_item.pk).exists())


class SharedUserConsistencyTest(ItemPermissionsBase):
    """Що shared-користувач може зараз — і де модель прав роз'їжджається."""

    def test_shared_can_toggle_todo_item(self):
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:todo_item_toggle", args=[self.todo_item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.todo_item.refresh_from_db()
        self.assertTrue(self.todo_item.is_done)

    def test_shared_can_add_todo_item(self):
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:todo_item_add", args=[self.todo.pk]),
            {"text": "Яйця"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(self.todo.items.filter(text="Яйця").exists())

    def test_demonstrates_shared_cannot_delete_item_they_can_toggle_and_add(self):
        # ПОЛОМАНО: додавати й тогглити shared-користувачу можна,
        # видаляти — ні (delete фільтрує тільки власника).
        # Очікувана поведінка collaborator-ролі: видалення теж дозволене.
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:todo_item_delete", args=[self.todo_item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(TodoItem.objects.filter(pk=self.todo_item.pk).exists())

    def test_demonstrates_shared_cannot_delete_shop_item_they_can_toggle(self):
        # ПОЛОМАНО: та сама невідповідність у shopping-списках.
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:shop_item_delete", args=[self.shop_item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(ShopItem.objects.filter(pk=self.shop_item.pk).exists())


class GroupShoppingListPermissionsTest(TestCase):
    """Груповий список покупок: учасник групи його бачить, але не чіпає."""

    def setUp(self):
        self.owner = User.objects.create_user("gowner", password="pass123")
        self.member = User.objects.create_user("gmember", password="pass123")
        self.family = Group.objects.create(name="Сім'я")
        self.family.user_set.add(self.owner, self.member)
        self.shop = ShoppingList.objects.create(
            user=self.owner, title="Сімейні покупки", group=self.family
        )
        self.item = ShopItem.objects.create(shopping_list=self.shop, name="Сир")

    def test_group_member_sees_group_shopping_list(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse("notes_app:shopping_list"))
        self.assertContains(resp, "Сімейні покупки")

    def test_demonstrates_group_member_cannot_toggle_group_item(self):
        # ПОЛОМАНО: список груповий і учасник його бачить, але toggle-view
        # перевіряє тільки власника і shared_with — учасник групи отримує 404.
        self.client.force_login(self.member)
        resp = self.client.post(
            reverse("notes_app:shop_item_toggle", args=[self.item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.item.refresh_from_db()
        self.assertTrue(self.item.is_purchased)
