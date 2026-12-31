"""Windows 11 look for tkinter windows (Sun Valley theme, pip install sv-ttk).

    root = tk.Tk()
    scale = win11_style.setup(root)        # before the first widget
    ttk.Button(root, text="Run", style="Accent.TButton")
    ttk.Checkbutton(root, text="Option", style="Switch.TCheckbutton")
    ttk.Frame(root, style="Card.TFrame", padding=16)
    win11_style.tip(button, "What it does")
    mark = win11_style.check_list(tree, "Export", 60); mark(item, True)

Use ttk widgets. Classic tk.Button, tk.Checkbutton and tk.Entry keep their old look.
"""
import ctypes
import tkinter as tk
from tkinter import font as tkfont, ttk

try:
    import sv_ttk
except ImportError:
    sv_ttk = None  # The normal Windows theme is used instead.

PAGE, INK, MUTED, LINE = "#fafafa", "#1c1c1c", "#5f5f5f", "#e5e5e5"
ACCENT, ACCENT_SOFT, GREEN, WARNING = "#005fb8", "#9cc4e8", "#107c10", "#9d5d00"

# Name: (size in pixels at 100 %, Windows 11 family, Windows 10 family, weight there)
FONTS = {"SunValleyCaptionFont": (12, "Segoe UI Variable Small", "Segoe UI", "normal"),
         "SunValleyBodyFont": (14, "Segoe UI Variable Text", "Segoe UI", "normal"),
         "SunValleyBodyStrongFont": (14, "Segoe UI Variable Text Semibold", "Segoe UI Semibold", "normal"),
         "SunValleyBodyLargeFont": (18, "Segoe UI Variable Text", "Segoe UI", "normal"),
         "SunValleySubtitleFont": (20, "Segoe UI Variable Display Semibold", "Segoe UI Semibold", "normal"),
         "SunValleyTitleFont": (28, "Segoe UI Variable Display Semibold", "Segoe UI Semibold", "normal")}
CAPTION, BODY, STRONG, LARGE, SUBTITLE, TITLE = FONTS


# The theme fills large widgets with thousands of tiny image tiles, which takes up to half a second per
# widget. While it loads, FAST notes every stretchable image and fixes the minimum size of its element.
# Then it enlarges the images once, so that a few tiles are enough. The look stays the same.
FAST = r"""
namespace eval win11 { variable border; array set border {} }
rename ttk::style win11::style
proc ttk::style args {
  if {[lrange $args 0 1] eq "element create" && [lindex $args 3] eq "image"} {
    set spec [lindex $args 4]
    array set options [lrange $args 5 end]
    if {[info exists options(-border)]} {
      set images [lindex $spec 0]
      foreach {state image} [lrange $spec 1 end] { lappend images $image }
      foreach image $images { set win11::border($image) $options(-border) }
      foreach {option value} [list -width [image width [lindex $spec 0]] -height [image height [lindex $spec 0]]] {
        if {![info exists options($option)]} { lappend args $option $value }
      }
    }
  }
  uplevel 1 [list win11::style {*}$args]
}
"""
ENLARGE = r"""
rename ttk::style {}
rename win11::style ttk::style
foreach {image border} [array get win11::border] {
  set w [image width $image]; set h [image height $image]
  set bx [lindex $border 0]; set by [lindex $border end]
  # Bars and troughs grow only along their length.
  set W [expr {$w > 2*$bx && ($w >= $h || $by == $bx) ? 600 : $w}]
  set H [expr {$h > 2*$by && ($h >= $w || $by == $bx) ? ($h >= 40 ? 600 : 60) : $h}]
  if {$w < 12 && $h > $w} { set W $w; set H 600 }
  if {$h < 12 && $w > $h} { set H $h; set W 600 }
  set small [image create photo]
  $small copy $image
  $image configure -width $W -height $H
  $image blank
  foreach {x0 x1 X0 X1} [list 0 $bx 0 $bx  $bx [expr {$w-$bx}] $bx [expr {$W-$bx}]  [expr {$w-$bx}] $w [expr {$W-$bx}] $W] {
    foreach {y0 y1 Y0 Y1} [list 0 $by 0 $by  $by [expr {$h-$by}] $by [expr {$H-$by}]  [expr {$h-$by}] $h [expr {$H-$by}] $H] {
      if {$x1 > $x0 && $y1 > $y0 && $X1 > $X0 && $Y1 > $Y0} {
        $image copy $small -from $x0 $y0 $x1 $y1 -to $X0 $Y0 $X1 $Y1
      }
    }
  }
  image delete $small
}
"""


def _load(root):
    """Load the theme with large images."""
    if not hasattr(root, "_sv_ttk_loaded"):
        root.tk.eval(FAST)
        try:
            sv_ttk.get_theme(root)
        finally:
            root.tk.eval(ENLARGE)
    sv_ttk.set_theme("light", root)


def setup(root):
    """Apply the look to a new Tk root and all its later windows. Returns the screen scale (1 = 100 %)."""
    scale = root.winfo_fpixels("1i") / 96
    if sv_ttk:
        _load(root)
    families, existing = set(tkfont.families(root)), set(tkfont.names(root))
    for name, (size, modern, older, weight) in FONTS.items():
        look = {"family": modern if modern in families else older, "size": -round(size * scale), "weight": weight}
        tkfont.Font(root, name=name, exists=name in existing, **look)
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        tkfont.nametofont(name, root).configure(**tkfont.nametofont(BODY, root).actual())
    for kind in ("TEntry", "TCombobox", "TSpinbox"):
        root.option_add(f"*{kind}.font", BODY)
    style = ttk.Style(root)
    if sv_ttk:
        root.tk.call("configure_colors")
    else:
        style.configure(".", background=PAGE, font=BODY)
    style.configure("Treeview", rowheight=round(32 * scale), font=BODY)
    style.configure("Heading", font=CAPTION)
    style.configure("Accent.TButton", font=STRONG)
    style.configure("Muted.TLabel", foreground=MUTED, font=CAPTION)
    root.configure(background=PAGE)
    root.option_add("*Toplevel.background", PAGE)
    for kind in ("Tk", "Toplevel"):
        root.bind_class(kind, "<Map>", _title_bar, add="+")
    return scale


def check_list(tree, title, width):
    """Turn the first column (#0) of a Treeview into Windows 11 checkboxes. Returns mark(item, on)."""
    tree.configure(show="tree headings")
    tree.heading("#0", text=title)
    tree.column("#0", width=width, minwidth=width, anchor="center", stretch=False)
    try:
        boxes = [tree.tk.eval(f"set ttk::theme::sv_light::I({name})") for name in ("check-unsel-rest", "check-rest")]
    except tk.TclError:  # Without the theme.
        return lambda item, on: tree.item(item, text="\u2611" if on else "\u2610")
    # Only the picture, in the middle of the cell. The usual layout keeps room for an arrow.
    ttk.Style(tree).layout("Check.Treeview.Item", [("Treeitem.image", {"sticky": ""})])
    ttk.Style(tree).layout("Check.Treeview", ttk.Style(tree).layout("Treeview"))
    tree.configure(style="Check.Treeview")
    return lambda item, on: tree.item(item, image=boxes[bool(on)])


def _title_bar(event):
    """Give the title bar the colour of the page. Windows 10 ignores this."""
    try:
        r, g, b = (value >> 8 for value in event.widget.winfo_rgb(PAGE))
        color = ctypes.c_int(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(event.widget.wm_frame(), 16)), 35, ctypes.byref(color), 4)
    except (OSError, AttributeError, ValueError, tk.TclError):
        pass


def tip(widget, text):
    """Explain a control when the mouse rests on it."""
    state = {"job": None, "box": None}

    def show():
        state["job"] = None
        box = state["box"] = tk.Toplevel(widget)
        box.wm_overrideredirect(True)
        box.attributes("-topmost", True)
        tk.Label(box, text=text, justify="left", wraplength=320, bg="#ffffff", fg=INK, font=CAPTION,
                 padx=10, pady=6, highlightthickness=1, highlightbackground="#d0d0d0").pack()
        box.update_idletasks()
        x = min(widget.winfo_rootx(), widget.winfo_rootx() + widget.winfo_width() - 20)
        y = widget.winfo_rooty() - box.winfo_reqheight() - 6
        box.wm_geometry(f"+{x}+{y if y > 0 else widget.winfo_rooty() + widget.winfo_height() + 6}")

    def hide(_=None):
        if state["job"]:
            widget.after_cancel(state["job"])
        if state["box"]:
            state["box"].destroy()
        state["job"] = state["box"] = None

    def enter(_):
        hide()
        state["job"] = widget.after(500, show)

    widget.bind("<Enter>", enter, add="+")
    for event in ("<Leave>", "<Button-1>", "<Destroy>"):
        widget.bind(event, hide, add="+")
