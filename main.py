from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sqlite3
from datetime import datetime
from typing import List, Optional
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
import random
import os

app = FastAPI(title="School Schedule API", version="1.4")

# Настройки CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Модели данных
class Lesson(BaseModel):
    class_name: str
    day_of_week: str
    subject: str
    classroom: str
    lesson_number: int


class LessonUpdate(BaseModel):
    class_name: Optional[str] = None
    day_of_week: Optional[str] = None
    subject: Optional[str] = None
    classroom: Optional[str] = None
    lesson_number: Optional[int] = None


class ClassCreate(BaseModel):
    class_name: str


# Стандартные данные
SUBJECTS = [
    "Математика", "Русский язык", "Литература", "Физика", "Химия",
    "Биология", "История", "Обществознание", "География", "Информатика",
    "Иностранный язык", "Физкультура", "Музыка", "ИЗО", "Технология",
    "ОБЖ", "Астрономия", "Экономика", "Право", "МХК", "Психология"
]

CLASSROOMS = [f"{num}" for num in range(101, 401)] + ["Спортзал", "Актовый зал", "Библиотека", "Лаборатория",
                                                      "Компьютерный класс"]
DAYS_OF_WEEK = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]


# Функция инициализации БД
def init_db():
    try:
        conn = sqlite3.connect('school_schedule.db')
        cursor = conn.cursor()

        # Таблица уроков
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT NOT NULL,
            day_of_week TEXT NOT NULL,
            subject TEXT NOT NULL,
            classroom TEXT NOT NULL,
            lesson_number INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        # Таблица классов
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        # Создаем индексы для производительности
        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_lessons_class_day 
        ON lessons (class_name, day_of_week)
        ''')

        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_lessons_class_day_number 
        ON lessons (class_name, day_of_week, lesson_number)
        ''')

        # Проверяем, есть ли данные
        cursor.execute("SELECT COUNT(*) FROM lessons")
        if cursor.fetchone()[0] == 0:
            print("📚 Добавляю тестовые уроки...")
            # Добавляем тестовые данные
            test_data = [
                ("5А", "Понедельник", "Математика", "101", 1),
                ("5А", "Понедельник", "Русский язык", "102", 2),
                ("5А", "Понедельник", "Физкультура", "Спортзал", 3),
                ("5А", "Вторник", "Литература", "103", 1),
                ("5А", "Вторник", "История", "104", 2),
                ("6Б", "Понедельник", "Алгебра", "201", 1),
                ("6Б", "Понедельник", "Геометрия", "202", 2),
                ("6Б", "Вторник", "Физика", "301", 1),
                ("7В", "Понедельник", "Химия", "302", 1),
                ("7В", "Среда", "Биология", "303", 1),
            ]

            for data in test_data:
                cursor.execute('''
                INSERT OR IGNORE INTO lessons (class_name, day_of_week, subject, classroom, lesson_number)
                VALUES (?, ?, ?, ?, ?)
                ''', data)

        # Проверяем классы
        cursor.execute("SELECT COUNT(*) FROM classes")
        if cursor.fetchone()[0] == 0:
            print("📝 Добавляю тестовые классы...")
            test_classes = ["5А", "6Б", "7В", "8А", "9Б", "10А", "11Б"]
            for cls in test_classes:
                cursor.execute("INSERT OR IGNORE INTO classes (class_name) VALUES (?)", (cls,))

        conn.commit()
        conn.close()
        print("✅ База данных инициализирована")

    except Exception as e:
        print(f"❌ Ошибка инициализации БД: {e}")


# Инициализируем БД при старте
init_db()


def get_db_connection():
    """Получить соединение с базой данных"""
    conn = sqlite3.connect('school_schedule.db')
    conn.row_factory = sqlite3.Row
    return conn


# Эндпоинты
@app.get("/")
def read_root():
    return {"message": "School Schedule API v1.4", "status": "running"}


@app.get("/health")
def health_check():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM lessons")
        lessons = cursor.fetchone()['count']
        cursor.execute("SELECT COUNT(*) as count FROM classes")
        classes = cursor.fetchone()['count']
        conn.close()

        return {
            "status": "ok",
            "version": "1.4",
            "lessons": lessons,
            "classes": classes,
            "endpoints": {
                "GET /classes": "Получить все классы",
                "POST /classes": "Добавить класс",
                "GET /lessons/class/{class}/day/{day}": "Уроки по классу и дню",
                "POST /lessons": "Добавить урок",
                "PUT /lessons/{id}": "Обновить урок",
                "DELETE /lessons/{id}": "Удалить урок"
            }
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# === КЛАССЫ ===
@app.get("/classes")
def get_all_classes():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT class_name FROM classes ORDER BY class_name")
    db_classes = [row['class_name'] for row in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT class_name FROM lessons ORDER BY class_name")
    lesson_classes = [row['class_name'] for row in cursor.fetchall()]

    conn.close()

    all_classes = list(set(db_classes + lesson_classes))
    all_classes.sort()

    return {"classes": all_classes, "total": len(all_classes)}


@app.post("/classes")
def create_class(class_data: ClassCreate):
    class_name = class_data.class_name.strip()

    if not class_name:
        raise HTTPException(status_code=400, detail="Название класса не может быть пустым")

    # Проверка формата
    import re
    if not re.match(r'^\d{1,2}[А-ЯЁ]$', class_name):
        raise HTTPException(status_code=400, detail="Неверный формат. Используйте: цифры + буква (например: 5А, 10Б)")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Проверяем существование
    cursor.execute("SELECT class_name FROM classes WHERE class_name = ?", (class_name,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail=f"Класс {class_name} уже существует")

    # Добавляем класс
    cursor.execute("INSERT INTO classes (class_name) VALUES (?)", (class_name,))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "message": f"Класс {class_name} успешно добавлен",
        "class_name": class_name
    }


@app.delete("/classes/{class_name}")
def delete_class(class_name: str):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT class_name FROM classes WHERE class_name = ?", (class_name,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail=f"Класс {class_name} не найден")

    cursor.execute("DELETE FROM classes WHERE class_name = ?", (class_name,))
    conn.commit()
    conn.close()

    return {"success": True, "message": f"Класс {class_name} удален"}


# === УРОКИ ===
@app.get("/lessons")
def get_all_lessons(limit: int = 100):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM lessons ORDER BY class_name, day_of_week, lesson_number LIMIT ?",
        (limit,)
    )
    lessons = cursor.fetchall()
    conn.close()

    return [dict(lesson) for lesson in lessons]


@app.get("/lessons/class/{class_name}")
def get_lessons_by_class(class_name: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM lessons WHERE class_name = ? ORDER BY day_of_week, lesson_number",
        (class_name,)
    )
    lessons = cursor.fetchall()
    conn.close()

    if not lessons:
        raise HTTPException(status_code=404, detail=f"Уроки для класса {class_name} не найдены")

    return [dict(lesson) for lesson in lessons]


@app.get("/lessons/day/{day}")
def get_lessons_by_day(day: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM lessons WHERE day_of_week = ? ORDER BY class_name, lesson_number",
        (day,)
    )
    lessons = cursor.fetchall()
    conn.close()

    if not lessons:
        raise HTTPException(status_code=404, detail=f"Уроки на {day} не найдены")

    return [dict(lesson) for lesson in lessons]


@app.get("/lessons/class/{class_name}/day/{day}")
def get_lessons_by_class_and_day(class_name: str, day: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM lessons WHERE class_name = ? AND day_of_week = ? ORDER BY lesson_number",
        (class_name, day)
    )
    lessons = cursor.fetchall()
    conn.close()

    return [dict(lesson) for lesson in lessons]


@app.post("/lessons")
def create_lesson(lesson: Lesson):
    print(f"📝 Получен запрос на добавление урока: {lesson.dict()}")

    # Валидация данных
    if not lesson.class_name or not lesson.day_of_week or not lesson.subject or not lesson.classroom:
        raise HTTPException(status_code=400, detail="Все поля обязательны для заполнения")

    if lesson.lesson_number < 1 or lesson.lesson_number > 10:
        raise HTTPException(status_code=400, detail="Номер урока должен быть от 1 до 10")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Проверяем, существует ли уже урок с таким номером в этот день для этого класса
        cursor.execute(
            "SELECT id FROM lessons WHERE class_name = ? AND day_of_week = ? AND lesson_number = ?",
            (lesson.class_name, lesson.day_of_week, lesson.lesson_number)
        )
        existing = cursor.fetchone()

        if existing:
            conn.close()
            raise HTTPException(
                status_code=400,
                detail=f"Урок с номером {lesson.lesson_number} уже существует для класса {lesson.class_name} в {lesson.day_of_week}"
            )

        # Добавляем урок
        cursor.execute(
            """
            INSERT INTO lessons (class_name, day_of_week, subject, classroom, lesson_number)
            VALUES (?, ?, ?, ?, ?)
            """,
            (lesson.class_name, lesson.day_of_week, lesson.subject, lesson.classroom, lesson.lesson_number)
        )

        conn.commit()
        lesson_id = cursor.lastrowid

        # Получаем добавленный урок для ответа
        cursor.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,))
        new_lesson = cursor.fetchone()

        conn.close()

        print(f"✅ Урок успешно добавлен с ID: {lesson_id}")

        return {
            "success": True,
            "message": "Урок успешно добавлен",
            "id": lesson_id,
            "lesson": dict(new_lesson) if new_lesson else None
        }

    except HTTPException:
        conn.close()
        raise
    except Exception as e:
        conn.close()
        print(f"❌ Ошибка при добавлении урока: {e}")
        raise HTTPException(status_code=500, detail=f"Ошибка при добавлении урока: {str(e)}")


@app.put("/lessons/{lesson_id}")
def update_lesson(lesson_id: int, lesson_update: LessonUpdate):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Проверяем существование урока
    cursor.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,))
    existing_lesson = cursor.fetchone()

    if not existing_lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="Урок не найден")

    # Подготавливаем данные для обновления
    update_fields = {}
    for field, value in lesson_update.dict(exclude_unset=True).items():
        if value is not None:
            update_fields[field] = value

    if not update_fields:
        conn.close()
        raise HTTPException(status_code=400, detail="Нет данных для обновления")

    # Если меняем номер урока, проверяем конфликты
    if 'lesson_number' in update_fields:
        check_class = update_fields.get('class_name', existing_lesson['class_name'])
        check_day = update_fields.get('day_of_week', existing_lesson['day_of_week'])
        check_number = update_fields.get('lesson_number', existing_lesson['lesson_number'])

        cursor.execute(
            "SELECT id FROM lessons WHERE class_name = ? AND day_of_week = ? AND lesson_number = ? AND id != ?",
            (check_class, check_day, check_number, lesson_id)
        )
        conflict = cursor.fetchone()

        if conflict:
            conn.close()
            raise HTTPException(
                status_code=400,
                detail=f"Урок с номером {check_number} уже существует для класса {check_class} в {check_day}"
            )

    # Выполняем обновление
    set_clause = ", ".join([f"{field} = ?" for field in update_fields.keys()])
    values = list(update_fields.values())
    values.append(lesson_id)

    cursor.execute(f"UPDATE lessons SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()

    return {
        "success": True,
        "message": "Урок успешно обновлен",
        "lesson_id": lesson_id,
        "updated_fields": update_fields
    }


@app.delete("/lessons/{lesson_id}")
def delete_lesson(lesson_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,))
    lesson = cursor.fetchone()

    if not lesson:
        conn.close()
        raise HTTPException(status_code=404, detail="Урок не найден")

    cursor.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "message": f"Урок с ID {lesson_id} успешно удален"
    }


# === ОБЩИЕ ЭНДПОИНТЫ ===
@app.get("/days")
def get_all_days():
    return {"days": DAYS_OF_WEEK, "total": len(DAYS_OF_WEEK)}


@app.get("/subjects")
def get_all_subjects():
    return {"subjects": SUBJECTS, "total": len(SUBJECTS)}


@app.get("/classrooms")
def get_all_classrooms():
    return {"classrooms": CLASSROOMS, "total": len(CLASSROOMS)}


@app.get("/lessons/{lesson_id}")
def get_lesson_by_id(lesson_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,))
    lesson = cursor.fetchone()
    conn.close()

    if not lesson:
        raise HTTPException(status_code=404, detail="Урок не найден")

    return dict(lesson)


@app.get("/system/info")
def get_system_info():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM lessons")
    lessons = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) as count FROM classes")
    classes = cursor.fetchone()['count']

    conn.close()

    return {
        "lessons": lessons,
        "classes": classes,
        "days": len(DAYS_OF_WEEK),
        "subjects": len(SUBJECTS),
        "classrooms": len(CLASSROOMS),
        "version": "1.4"
    }


@app.post("/generate-test-data")
def generate_test_data(num_classes: int = 5, lessons_per_class: int = 3):
    """Генерация тестовых данных"""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Получаем существующие классы
    cursor.execute("SELECT class_name FROM classes")
    existing_classes = [row['class_name'] for row in cursor.fetchall()]

    # Добавляем новые классы если нужно
    test_classes = ["5А", "6Б", "7В", "8А", "9Б", "10А", "11Б"]
    new_classes = [c for c in test_classes if c not in existing_classes]

    for class_name in new_classes[:num_classes]:
        cursor.execute("INSERT OR IGNORE INTO classes (class_name) VALUES (?)", (class_name,))

    # Генерируем уроки
    total_lessons_added = 0

    for class_name in test_classes[:num_classes]:
        for day in random.sample(DAYS_OF_WEEK, min(3, len(DAYS_OF_WEEK))):
            for lesson_num in range(1, min(lessons_per_class + 1, 5)):
                try:
                    cursor.execute(
                        "INSERT OR IGNORE INTO lessons (class_name, day_of_week, subject, classroom, lesson_number) VALUES (?, ?, ?, ?, ?)",
                        (class_name, day, random.choice(SUBJECTS), random.choice(CLASSROOMS), lesson_num)
                    )
                    total_lessons_added += 1
                except:
                    pass

    conn.commit()
    conn.close()

    return {
        "success": True,
        "message": f"Сгенерировано {total_lessons_added} уроков",
        "lessons_added": total_lessons_added,
        "classes_added": len(new_classes[:num_classes])
    }


@app.post("/reset-database")
def reset_database():
    """Сброс базы данных"""
    try:
        if os.path.exists('school_schedule.db'):
            os.remove('school_schedule.db')
        init_db()
        return {"success": True, "message": "База данных сброшена"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка сброса: {str(e)}")


if __name__ == "__main__":
    print("=" * 60)
    print("🎓 School Schedule API версия 1.4")
    print("=" * 60)
    print("✨ Исправлено добавление уроков")
    print("📊 Подробное логирование")
    print("=" * 60)

    init_db()

    print("\n🚀 API запущен!")
    print("📄 Документация: http://127.0.0.1:8000/docs")
    print("\n🔧 Отладка:")
    print("   Для проверки добавления урока используйте:")
    print("   curl -X POST http://127.0.0.1:8000/lessons \\")
    print('        -H "Content-Type: application/json" \\')
    print(
        '        -d \'{"class_name":"5А","day_of_week":"Понедельник","subject":"Математика","classroom":"101","lesson_number":1}\'')
    print("=" * 60)

    uvicorn.run(app, host="127.0.0.1", port=8000, reload=True)