"""
main.py — UniSchedule (all-in-one: FastAPI backend + Window 1 + Window 2)
Run: python main.py
"""
import threading
import sqlite3
import time

import uvicorn
import requests
import flet as ft
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ─────────────────────────────────────────────────────────────────────────────
# BACKEND
# ─────────────────────────────────────────────────────────────────────────────
DATABASE = "unischedule.db"

api = FastAPI(title="UniSchedule")
api.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            CourseID     INTEGER PRIMARY KEY AUTOINCREMENT,
            CourseName   TEXT    NOT NULL,
            Credits      INTEGER NOT NULL,
            LecturerName TEXT    NOT NULL
        )
    """)
    if conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO courses (CourseName, Credits, LecturerName) VALUES (?,?,?)",
            [
                ("Software Engineering", 4, "Dr. Akhundov"),
                ("Databases",            3, "Prof. Aliyev"),
                ("Networks",             3, "Dr. Hasanov"),
            ],
        )
    conn.commit()
    conn.close()


class CourseIn(BaseModel):
    CourseName:   str = Field(..., min_length=3,  max_length=100)
    Credits:      int = Field(..., ge=1, le=6)
    LecturerName: str = Field(..., min_length=5,  max_length=100)


@api.get("/courses")
def get_courses():
    conn = get_db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM courses").fetchall()]
    conn.close()
    return rows


@api.post("/courses", status_code=201)
def add_course(course: CourseIn):
    conn = get_db()
    conn.execute(
        "INSERT INTO courses (CourseName, Credits, LecturerName) VALUES (?,?,?)",
        (course.CourseName, course.Credits, course.LecturerName),
    )
    conn.commit()
    conn.close()
    return {"message": "Course added successfully"}


@api.delete("/courses/{id}")
def delete_course(id: int):
    conn = get_db()
    affected = conn.execute("DELETE FROM courses WHERE CourseID=?", (id,)).rowcount
    conn.commit()
    conn.close()
    if affected == 0:
        raise HTTPException(status_code=404, detail="Course not found")
    return {"message": "Course deleted successfully"}


def start_backend():
    init_db()
    uvicorn.run(api, host="127.0.0.1", port=8000, log_level="warning")


# ─────────────────────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────────────────────
API_URL      = "http://localhost:8000"
APPBAR_BG    = "#4A3080"
PAGE_BG      = "#E5E0F1"
TABLE_HEADER = "#383748"
TEXT_BOX_BG  = "#D2E3ED"
EVEN_ROW     = "#FFFFFF"
ODD_ROW      = "#EDE7F6"
POST_BTN     = "#4A3080"
DELETE_BTN   = "#B92626"
SNACKBAR_BG  = "#242436"


def border_all(width, color):
    s = ft.BorderSide(width, color)
    return ft.Border(left=s, right=s, top=s, bottom=s)


def main(page: ft.Page):
    page.title = "UniSchedule"
    page.bgcolor = PAGE_BG
    page.theme_mode = ft.ThemeMode.LIGHT
    page.window_width = 860
    page.window_height = 740
    page.padding = 0

    # ── Footer tab bar builder (added to each view) ───────────────
    def make_footer(selected: int):
        labels = ["Timetable", "Courses", "Rooms"]
        tabs = []
        for i, label in enumerate(labels):
            is_selected = i == selected
            tabs.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                label,
                                size=13,
                                weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.W_400,
                                color=APPBAR_BG if is_selected else "#999999",
                            ),
                            ft.Container(
                                height=3,
                                bgcolor=APPBAR_BG if is_selected else "transparent",
                                border_radius=2,
                            ),
                        ],
                        spacing=4,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    expand=True,
                    padding=ft.Padding(left=0, right=0, top=8, bottom=0),
                )
            )
        return ft.Container(
            content=ft.Row(tabs, spacing=0),
            bgcolor="white",
            height=50,
            border=ft.Border(top=ft.BorderSide(1, "#E0E0E0")),
        )

    # ── Shared helpers ────────────────────────────────────────────
    def show_snackbar(msg):
        snack = ft.SnackBar(
            content=ft.Text(msg, color="white"),
            bgcolor=SNACKBAR_BG,
            open=True,
        )
        page.overlay.append(snack)
        page.update()

    def section_label(text):
        return ft.Container(
            content=ft.Text(text, color="white", size=12, weight=ft.FontWeight.W_500),
            bgcolor=APPBAR_BG,
            padding=ft.Padding(left=14, right=14, top=6, bottom=6),
            border_radius=4,
        )

    def hdr(label):
        return ft.DataColumn(
            ft.Text(label, color="white", weight=ft.FontWeight.BOLD, size=13)
        )

    def make_rows(courses):
        return [
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(str(c["CourseID"]))),
                    ft.DataCell(ft.Text(c["CourseName"])),
                    ft.DataCell(ft.Text(str(c["Credits"]))),
                    ft.DataCell(ft.Text(c["LecturerName"])),
                ],
                color=EVEN_ROW if i % 2 == 0 else ODD_ROW,
            )
            for i, c in enumerate(courses)
        ]

    def fetch_courses():
        return requests.get(f"{API_URL}/courses", timeout=5).json()

    # ─────────────────────────────────────────────────────────────
    # WINDOW 1
    # ─────────────────────────────────────────────────────────────
    w1_progress = ft.ProgressBar(color=APPBAR_BG, bgcolor="#C8BEE8", visible=False)
    w1_summary  = ft.Text("Total Credits: —", size=15, weight=ft.FontWeight.W_600, color="#1A1A2E")
    w1_table    = ft.DataTable(
        columns=[hdr("CourseID"), hdr("CourseName"), hdr("Credits"), hdr("LecturerName")],
        rows=[],
        heading_row_color=TABLE_HEADER,
        heading_row_height=46,
        data_row_max_height=42,
        column_spacing=30,
        border=border_all(1, "#C0B8D8"),
        border_radius=6,
        expand=True,
    )

    # Bottom sheet state & controls
    sheet_expanded = [False]
    sheet_detail = ft.Column(
        [
            ft.Text("Software Engineering · 4 credits · Dr. Akhundov", size=13, color="#2D2D4E"),
            ft.Text("Databases · 3 credits · Prof. Aliyev",             size=13, color="#2D2D4E"),
            ft.Text("Networks · 3 credits · Dr. Hasanov",               size=13, color="#2D2D4E"),
        ],
        visible=False,
        spacing=4,
    )
    sheet_hint = ft.Text(
        "...Tap drag handle to expand full details",
        size=11,
        color="#7A7A9A",
        italic=True,
    )

    def toggle_sheet(e):
        sheet_expanded[0] = not sheet_expanded[0]
        sheet_detail.visible = sheet_expanded[0]
        sheet_hint.visible   = not sheet_expanded[0]
        page.update()

    bottom_sheet = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.DRAG_HANDLE, color="#4A3080", size=24),
                        ft.Container(width=8),
                        ft.Text("BOTTOM SHEET", size=12, weight=ft.FontWeight.BOLD, color="#4A3080"),
                    ],
                ),
                ft.Text("Software Engineering · 4 credits · Dr. Akhundov", size=13, color="#2D2D4E"),
                sheet_detail,
                sheet_hint,
            ],
            spacing=6,
        ),
        bgcolor="#F3EFF9",
        padding=ft.Padding(left=16, right=16, top=16, bottom=16),
        border_radius=8,
        border=border_all(1, "#C8BEE8"),
        height=120,
        on_click=toggle_sheet,
    )

    def load_w1():
        w1_progress.visible = True
        page.update()
        try:
            courses = fetch_courses()
            w1_table.rows = make_rows(courses)
            w1_summary.value = f"Total Credits: {sum(c['Credits'] for c in courses)}"
        except Exception as ex:
            show_snackbar(f"Error: {ex}")
        finally:
            w1_progress.visible = False
            page.update()

    view1 = ft.View(
        route="/",
        bgcolor=PAGE_BG,
        padding=16,
        appbar=ft.AppBar(
            title=ft.Text("UniSchedule", color="white", weight=ft.FontWeight.BOLD, size=20),
            bgcolor=APPBAR_BG,
            actions=[
                ft.ElevatedButton("Add / Delete", bgcolor="white", color=APPBAR_BG, on_click=lambda e: go_to_w2(e)),
                ft.Container(width=10),
            ],
        ),
        controls=[
            ft.Column(
                [
                    # GET label
                    section_label("GET /courses — loads data from FastAPI"),
                    w1_progress,
                    # DataTable
                    ft.Container(
                        content=ft.Column([w1_table], scroll=ft.ScrollMode.AUTO),
                        expand=True,
                        border_radius=8,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    ),
                    ft.Divider(color="#C0B8D8", height=1),
                    # Total credits box (label inside)
                    ft.Container(
                        content=ft.Column([
                            ft.Text("Text widget — Total Course Credits", size=11, color="#4A3080", italic=True, weight=ft.FontWeight.W_500),
                            ft.Row([
                                ft.Icon(ft.Icons.SCHOOL, color=APPBAR_BG, size=20),
                                ft.Container(width=8),
                                w1_summary,
                            ]),
                        ], spacing=4),
                        bgcolor=TEXT_BOX_BG,
                        padding=ft.Padding(left=20, right=20, top=12, bottom=12),
                        border_radius=8,
                        border=border_all(1, "#B0C8D8"),
                    ),
                    # Bottom sheet
                    bottom_sheet,
                    # Footer
                    make_footer(1),
                ],
                expand=True,
                spacing=10,
            )
        ],
    )

    # ─────────────────────────────────────────────────────────────
    # WINDOW 2
    # ─────────────────────────────────────────────────────────────
    w2_progress = ft.ProgressBar(color=APPBAR_BG, bgcolor="#C8BEE8", visible=False)
    w2_table    = ft.DataTable(
        columns=[hdr("CourseID"), hdr("CourseName"), hdr("Credits"), hdr("LecturerName")],
        rows=[],
        heading_row_color=TABLE_HEADER,
        heading_row_height=42,
        data_row_max_height=38,
        column_spacing=24,
        border=border_all(1, "#C0B8D8"),
        border_radius=6,
        expand=True,
    )

    # 2×2 form layout: [CourseID | CourseName] / [Credits | LecturerName]
    tf_course_id = ft.TextField(label="CourseID",       bgcolor="white", expand=True, keyboard_type=ft.KeyboardType.NUMBER, border_color=DELETE_BTN, focused_border_color=DELETE_BTN)
    tf_name      = ft.TextField(label="CourseName",     bgcolor="white", expand=True, border_color=APPBAR_BG, focused_border_color=APPBAR_BG)
    tf_credits   = ft.TextField(label="Credits (1–6)",  bgcolor="white", expand=True, keyboard_type=ft.KeyboardType.NUMBER, border_color=APPBAR_BG, focused_border_color=APPBAR_BG)
    tf_lecturer  = ft.TextField(label="LecturerName",   bgcolor="white", expand=True, border_color=APPBAR_BG, focused_border_color=APPBAR_BG)

    def load_w2():
        w2_progress.visible = True
        page.update()
        try:
            w2_table.rows = make_rows(fetch_courses())
        except Exception as ex:
            show_snackbar(f"Error: {ex}")
        finally:
            w2_progress.visible = False
            page.update()

    def add_course(e):
        name     = tf_name.value.strip()
        credits_ = tf_credits.value.strip()
        lecturer = tf_lecturer.value.strip()

        # Client-side validation
        if not name and not credits_ and not lecturer:
            show_snackbar("All fields are required.")
            return
        if not name:
            show_snackbar("CourseName is required (min 3 characters).")
            return
        if len(name) < 3:
            show_snackbar("CourseName must be at least 3 characters.")
            return
        if not credits_:
            show_snackbar("Credits is required (1–6).")
            return
        if not lecturer:
            show_snackbar("LecturerName is required (min 5 characters).")
            return
        if len(lecturer) < 5:
            show_snackbar("LecturerName must be at least 5 characters.")
            return
        try:
            credits_int = int(credits_)
        except ValueError:
            show_snackbar("Credits must be a number.")
            return
        if credits_int < 1 or credits_int > 6:
            show_snackbar("Credits must be between 1 and 6.")
            return

        try:
            resp = requests.post(f"{API_URL}/courses",
                json={"CourseName": name, "Credits": credits_int, "LecturerName": lecturer}, timeout=5)
            if resp.status_code == 201:
                show_snackbar("Record added / deleted successfully!")
                tf_name.value = tf_credits.value = tf_lecturer.value = ""
                load_w2()
            else:
                detail = resp.json().get("detail", "")
                if isinstance(detail, list) and detail:
                    show_snackbar(f"Error: {detail[0].get('msg', 'Invalid input')}")
                else:
                    show_snackbar(f"Error: {detail}")
        except Exception as ex:
            show_snackbar(f"Error: {ex}")

    def delete_course(e):
        cid = tf_course_id.value.strip()
        if not cid:
            show_snackbar("Enter a CourseID to delete.")
            return
        try:
            resp = requests.delete(f"{API_URL}/courses/{cid}", timeout=5)
            if resp.status_code == 200:
                show_snackbar("Record added / deleted successfully!")
                tf_course_id.value = ""
                load_w2()
            elif resp.status_code == 404:
                show_snackbar("Course not found.")
            else:
                show_snackbar(f"Server error: {resp.status_code}")
        except Exception as ex:
            show_snackbar(f"Error: {ex}")

    def go_to_w2(e):
        load_w2()
        page.views.append(view2)
        page.update()

    def go_back(e):
        page.views.pop()
        load_w1()
        page.update()

    view2 = ft.View(
        route="/add",
        bgcolor=PAGE_BG,
        padding=16,
        scroll=ft.ScrollMode.AUTO,
        appbar=ft.AppBar(
            leading=ft.TextButton("← Back", style=ft.ButtonStyle(color={"": "white"}), on_click=go_back),
            leading_width=90,
            title=ft.Text("Add Course", color="white", weight=ft.FontWeight.BOLD, size=20),
            center_title=True,
            bgcolor=APPBAR_BG,
        ),
        controls=[
            ft.Column(
                [
                    section_label("Table: Courses — GET /courses"),
                    w2_progress,
                    ft.Container(
                        content=ft.Column([w2_table], scroll=ft.ScrollMode.AUTO),
                        height=200,
                        border_radius=8,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    ),
                    ft.Divider(color="#C0B8D8", height=1),
                    section_label("Add New Record — POST /courses"),
                    # Row 1: CourseID | CourseName
                    ft.Row([tf_course_id, tf_name], spacing=12),
                    # Row 2: Credits | LecturerName
                    ft.Row([tf_credits, tf_lecturer], spacing=12),
                    # Buttons
                    ft.Row(
                        [
                            ft.ElevatedButton("POST Add", bgcolor=POST_BTN,   color="white", width=160, height=44, on_click=add_course,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4))),
                            ft.ElevatedButton("DELETE",   bgcolor=DELETE_BTN, color="white", width=160, height=44, on_click=delete_course,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=4))),
                        ],
                        spacing=12,
                    ),
                ],
                spacing=12,
            )
        ],
    )

    # ── Start on Window 1 ─────────────────────────────────────────
    page.views.clear()
    page.views.append(view1)
    page.update()
    load_w1()


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    threading.Thread(target=start_backend, daemon=True).start()
    time.sleep(1)
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8501)
