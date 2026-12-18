
import pytest

from services.accounts import validate_username, validate_password
from services.posts import validate_post_title, validate_post_content
from services.avatars import allowed_file
from io import BytesIO
from PIL import Image


# 1. Проверка правильности логина
@pytest.mark.parametrize("username", [
    "alice",
    "user123",
    "test_user",
    "abc",
])
def test_valid_username(username):
    assert validate_username(username) is True


# 2. Проверка неправильного логина
@pytest.mark.parametrize("username", [
    "Alisa",
    "ab",
    "user name",
    "user@123",
    "",
])
def test_invalid_username(username):
    assert validate_username(username) is False


# 3. Проверка пароля
@pytest.mark.parametrize("password", [
    "12345678",
    "Password123",
    "abcdefgh",
])
def test_valid_password(password):
    assert validate_password(password) is True


# 4. Проверка неправильного пароля
@pytest.mark.parametrize("password", [
    "1234567",
    "",
    "        ",
    "a" * 65,
])
def test_invalid_password(password):
    assert validate_password(password) is False


# 5. Проверка заголовка публикации
@pytest.mark.parametrize("title", [
    "Тест",
    "Моя публикация",
    "A" * 100,
])
def test_valid_post_title(title):
    assert validate_post_title(title) is True


@pytest.mark.parametrize("title", [
    "AB",
    "",
    "   ",
    "A" * 101,
])
def test_invalid_post_title(title):
    assert validate_post_title(title) is False


# 6. Проверка содержания публикации
@pytest.mark.parametrize("content", [
    "1234567890",
    "Это текст моей публикации.",
    "A" * 5000,
])
def test_valid_post_content(content):
    assert validate_post_content(content) is True


@pytest.mark.parametrize("content", [
    "123456789",
    "",
    "         ",
    "A" * 5001,
])
def test_invalid_post_content(content):
    assert validate_post_content(content) is False


# 7. Проверка расширения файла
@pytest.mark.parametrize("filename", [
    "avatar.png",
    "photo.jpg",
    "image.jpeg",
    "picture.PNG",
])
def test_allowed_avatar_extension(filename):
    assert allowed_file(filename) is True


@pytest.mark.parametrize("filename", [
    "document.pdf",
    "script.py",
    "archive.zip",
    "avatar.txt",
    "",
])
def test_disallowed_avatar_extension(filename):
    assert allowed_file(filename) is False


from services.posts import CreatePostService
from services.errors import ValidationError


def test_create_post_with_invalid_title_raises_error(app):
    with app.app_context():
        service = CreatePostService(
            user_id=1,
            title="AB",
            content="Это достаточно длинный текст."
        )

        with pytest.raises(ValidationError):
            service.execute()


# 1. Главная страница открывается успешно
def test_homepage_returns_200(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.mimetype == "text/html"


# 2. Получение списка публикаций через API
def test_get_posts_api(client):
    response = client.get("/api/posts")

    assert response.status_code == 200
    assert response.is_json

    posts = response.get_json()

    assert isinstance(posts, list)
    assert len(posts) == 3


# 3. Получение несуществующей публикации
def test_get_missing_post(client):
    response = client.get("/api/posts/9999")

    assert response.status_code == 404
    assert response.is_json
    assert "error" in response.get_json()


# 4. Успешная авторизация
def test_successful_login(client, csrf_headers):
    headers = csrf_headers(client)

    response = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "TestPassword123"
        },
        headers=headers
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")

    with client.session_transaction() as session:
        assert session["user_id"] == 1


# 5. Доступ без авторизации
def test_unauthorized_access_to_profile(client):
    response = client.get("/profile")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


# 6. Неправильный пароль
def test_login_with_wrong_password(client, csrf_headers):
    headers = csrf_headers(client)

    response = client.post(
        "/login",
        data={
            "username": "alice",
            "password": "wrongpassword"
        },
        headers=headers
    )

    assert response.status_code == 400
    assert "Неверный логин или пароль" in response.get_data(as_text=True)


# 7. Успешное создание публикации через API
def test_create_post_api(authenticated_client, csrf_headers, db):
    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/api/posts",
        json={
            "title": "Новая публикация",
            "content": "Это текст новой тестовой публикации."
        },
        headers=headers
    )

    assert response.status_code == 201

    post = response.get_json()

    assert post["title"] == "Новая публикация"
    assert post["user_id"] == 1

    saved_post = db.execute(
        "SELECT * FROM posts WHERE id = ?",
        (post["id"],)
    ).fetchone()

    assert saved_post is not None
    assert saved_post["title"] == "Новая публикация"


# 8. Создание публикации с неправильными данными
def test_create_post_with_invalid_data(
    authenticated_client, csrf_headers, db
):
    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/api/posts",
        json={
            "title": "AB",
            "content": "Это достаточно длинный текст публикации."
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.is_json
    assert "error" in response.get_json()

    count = db.execute(
        "SELECT COUNT(*) FROM posts"
    ).fetchone()[0]

    assert count == 3


# 9. Обычный пользователь не имеет доступа к админ-панели
def test_user_cannot_access_admin_panel(authenticated_client):
    response = authenticated_client.get("/admin/users")

    assert response.status_code == 403


# 10. Администратор имеет доступ к админ-панели
def test_admin_can_access_admin_panel(admin_client):
    response = admin_client.get("/admin/users")

    assert response.status_code == 200
    assert "alice" in response.get_data(as_text=True)



# 11. Изменение существующей публикации
def test_update_post(authenticated_client, csrf_headers, db):
    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/posts/1/edit",
        data={
            "title": "Изменённый заголовок",
            "content": "Новый текст публикации после редактирования."
        },
        headers=headers
    )

    assert response.status_code == 302

    post = db.execute(
        "SELECT title, content FROM posts WHERE id = 1"
    ).fetchone()

    assert post["title"] == "Изменённый заголовок"
    assert post["content"] == "Новый текст публикации после редактирования."


# 12. Удаление публикации
def test_delete_post(authenticated_client, csrf_headers, db):
    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/posts/3/delete",
        headers=headers
    )

    assert response.status_code == 302

    post = db.execute(
        "SELECT * FROM posts WHERE id = 3"
    ).fetchone()

    assert post is None


# 13. Успешная загрузка аватара
def test_upload_avatar(authenticated_client, csrf_headers, db, app):
    image = BytesIO()

    Image.new("RGB", (100, 100), color="red").save(
        image,
        format="PNG"
    )

    image.seek(0)

    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/profile/avatar",
        data={
            "avatar": (image, "test.png")
        },
        headers=headers,
        content_type="multipart/form-data"
    )

    assert response.status_code == 302

    profile = db.execute(
        "SELECT avatar_path FROM profiles WHERE user_id = 1"
    ).fetchone()

    assert profile["avatar_path"] is not None

    avatar_path = app.config["UPLOAD_FOLDER"] / profile["avatar_path"]

    assert avatar_path.exists()
    assert avatar_path.is_file()


# 14. Загрузка файла с запрещённым расширением
def test_upload_invalid_avatar(authenticated_client, csrf_headers):
    file = BytesIO(b"This is not an image")

    headers = csrf_headers(authenticated_client)

    response = authenticated_client.post(
        "/profile/avatar",
        data={
            "avatar": (file, "document.pdf")
        },
        headers=headers,
        content_type="multipart/form-data"
    )

    assert response.status_code == 400
    assert "Разрешены только файлы PNG и JPEG" in (
        response.get_data(as_text=True)
    )


# 15. Получение загруженного аватара
def test_download_avatar(
    authenticated_client, csrf_headers
):
    image = BytesIO()

    Image.new("RGB", (100, 100), color="blue").save(
        image,
        format="PNG"
    )

    image.seek(0)

    headers = csrf_headers(authenticated_client)

    authenticated_client.post(
        "/profile/avatar",
        data={"avatar": (image, "avatar.png")},
        headers=headers,
        content_type="multipart/form-data"
    )

    response = authenticated_client.get("/avatars/1")

    assert response.status_code == 200
    assert response.mimetype == "image/png"
    assert len(response.data) > 0
