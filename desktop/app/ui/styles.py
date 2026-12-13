LIGHT_QSS = """
QMainWindow, QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
#Sidebar {
    background-color: #0B1324;
    border-right: 1px solid #1E293B;
}
#Sidebar QPushButton {
    color: #CBD5E1;
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-weight: 600;
}
#Sidebar QPushButton:hover {
    background-color: #1E293B;
    color: #FFFFFF;
}
#Sidebar QPushButton[active="true"] {
    background-color: #2563EB;
    color: #FFFFFF;
}
#TopBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}
.Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover { background-color: #1D4ED8; }
QPushButton#PrimaryBtn:disabled { background-color: #93C5FD; }

QPushButton#DangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#DangerBtn:hover { background-color: #B91C1C; }

QPushButton#SecondaryBtn {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#SecondaryBtn:hover { background-color: #F1F5F9; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
    border: 1.5px solid #2563EB;
}
QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    gridline-color: #F1F5F9;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QHeaderView::section {
    background-color: #F1F5F9;
    color: #475569;
    font-weight: 700;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #E2E8F0;
}
"""

DARK_QSS = """
QMainWindow, QDialog {
    background-color: #070C18;
    color: #F1F5F9;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
#Sidebar {
    background-color: #0B1324;
    border-right: 1px solid #1E293B;
}
#Sidebar QPushButton {
    color: #94A3B8;
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-weight: 600;
}
#Sidebar QPushButton:hover {
    background-color: #1E293B;
    color: #FFFFFF;
}
#Sidebar QPushButton[active="true"] {
    background-color: #2563EB;
    color: #FFFFFF;
}
#TopBar {
    background-color: #0F172A;
    border-bottom: 1px solid #1E293B;
}
.Card {
    background-color: #0F172A;
    border: 1px solid #1E293B;
    border-radius: 12px;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover { background-color: #3B82F6; }
QPushButton#DangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#SecondaryBtn {
    background-color: #1E293B;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {
    background-color: #1E293B;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 10px;
}
QTableWidget {
    background-color: #0F172A;
    color: #F1F5F9;
    border: 1px solid #1E293B;
    border-radius: 10px;
    gridline-color: #1E293B;
    selection-background-color: #1E40AF;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background-color: #131C31;
    color: #94A3B8;
    font-weight: 700;
    padding: 8px;
    border: none;
    border-bottom: 1px solid #1E293B;
}
"""
