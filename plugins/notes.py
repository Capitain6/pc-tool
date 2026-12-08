"""Plugin exemple : bloc-notes rapide et persistant."""
import os
import customtkinter as ctk

PLUGIN = {
    "name": "Notes",
    "icon": "Rapport",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Outils",
    "description": "Un bloc-notes rapide, sauvegardé automatiquement sur le PC.",
}

NOTES_FILE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                          "PCTool", "notes.txt")


def build(app, page):
    ctk.CTkLabel(page, text="📝  Notes rapides",
                 font=("Segoe UI", 18, "bold"), text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Un bloc-notes persistant, sauvegardé localement.",
                 font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w", padx=16)

    box = ctk.CTkTextbox(page, height=380, fg_color=app.RAISED, text_color=app.TEXT,
                         border_color=app.BORDER, border_width=1, corner_radius=8,
                         font=("Segoe UI", 13))
    box.pack(fill="both", expand=True, padx=16, pady=12)

    try:
        if os.path.exists(NOTES_FILE):
            with open(NOTES_FILE, encoding="utf-8") as f:
                box.insert("0.0", f.read())
    except Exception:
        pass

    row = ctk.CTkFrame(page, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=(0, 14))
    status = ctk.CTkLabel(row, text="", font=("Segoe UI", 11), text_color=app.MUTED)

    def save():
        try:
            os.makedirs(os.path.dirname(NOTES_FILE), exist_ok=True)
            with open(NOTES_FILE, "w", encoding="utf-8") as f:
                f.write(box.get("0.0", "end"))
            status.configure(text="✔  Sauvegardé", text_color="#22c55e")
        except Exception as e:
            status.configure(text=f"✖  {e}", text_color="#ef4444")

    ctk.CTkButton(row, text="💾  Sauvegarder", command=save,
                  fg_color="#6366f1", hover_color="#4f46e5", text_color="#ffffff",
                  corner_radius=8, height=36, width=160).pack(side="left")
    status.pack(side="left", padx=12)
    # sauvegarde auto quand on quitte le champ
    box.bind("<FocusOut>", lambda e: save())
