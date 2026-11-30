"""
test_item_permissions.py — права доступу до айтемів списків (TodoItem, ShopItem).

Модель прав (одна на всі view, реалізована в selectors.py —
user_can_edit_todo_items / user_can_edit_shopping_items):

- Collaborator — власник, той, кому список розшарили, або учасник групи,
  якій належить список покупок. Collaborator може все з АЙТЕМАМИ:
  додавати, тогглити, видаляти.
- Сам список — тільки власник: перейменувати, розшарити, видалити.
  Запрошений список не видаляє і доступ далі не роздає.
- Сторонній не може нічого: ані бачити, ані чіпати.

Історія: до вирівнювання моделі три тести звідси (видалення айтемів
shared-користувачем і груповий тоггл) падали з 404 != 302 — кожна view
перевіряла права по-своєму, і відповіді роз'їжджалися. Обґрунтування
моделі — у permission-model-rationale-uk.md поруч із ревью.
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

    def test_shared_can_delete_todo_item(self):
        # Collaborator видаляє айтеми на тих самих правах, що додає й тогглить.
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:todo_item_delete", args=[self.todo_item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(TodoItem.objects.filter(pk=self.todo_item.pk).exists())

    def test_shared_can_delete_shop_item(self):
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:shop_item_delete", args=[self.shop_item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(ShopItem.objects.filter(pk=self.shop_item.pk).exists())


class ListOwnershipTest(ItemPermissionsBase):
    """Список як ціле — тільки власник. Запрошений працює з айтемами,
    але список не видаляє і доступ далі не роздає."""

    def test_shared_cannot_delete_todo_list(self):
        self.client.force_login(self.shared)
        self.client.post(reverse("notes_app:todo_delete", args=[self.todo.pk]))
        self.assertTrue(TodoList.objects.filter(pk=self.todo.pk).exists())

    def test_shared_cannot_delete_shopping_list(self):
        self.client.force_login(self.shared)
        self.client.post(reverse("notes_app:shopping_delete", args=[self.shop.pk]))
        self.assertTrue(ShoppingList.objects.filter(pk=self.shop.pk).exists())

    def test_shared_cannot_share_todo_list(self):
        self.client.force_login(self.shared)
        resp = self.client.post(
            reverse("notes_app:todo_share", args=[self.todo.pk]),
            {"username": "stranger"},
        )
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(self.todo.shared_with.filter(username="stranger").exists())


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

    def test_group_member_can_toggle_group_item(self):
        # Учасник групи — collaborator групового списку: тоггл працює.
        self.client.force_login(self.member)
        resp = self.client.post(
            reverse("notes_app:shop_item_toggle", args=[self.item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.item.refresh_from_db()
        self.assertTrue(self.item.is_purchased)

    def test_group_member_can_add_item_to_group_list(self):
        self.client.force_login(self.member)
        resp = self.client.post(
            reverse("notes_app:shop_item_add", args=[self.shop.pk]),
            {"name": "Молоко", "quantity": "1", "unit": "шт"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(self.shop.items.filter(name="Молоко").exists())

    def test_group_member_can_delete_group_item(self):
        self.client.force_login(self.member)
        resp = self.client.post(
            reverse("notes_app:shop_item_delete", args=[self.item.pk])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(ShopItem.objects.filter(pk=self.item.pk).exists())
