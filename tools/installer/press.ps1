# For test.ps1: press buttons in the windows of another program, and take pictures of the screen.
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type -Namespace Halo -Name Desktop -UsingNamespace System.Text -MemberDefinition @'
public delegate bool Each(IntPtr window, IntPtr data);
[DllImport("user32.dll")] static extern bool EnumWindows(Each each, IntPtr data);
[DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, Each each, IntPtr data);
[DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
[DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr window);
[DllImport("user32.dll")] static extern bool PostMessage(IntPtr window, uint message, IntPtr w, IntPtr l);
[DllImport("user32.dll", CharSet = CharSet.Unicode)]
static extern IntPtr SendMessageTimeout(IntPtr window, uint message, IntPtr w, StringBuilder l, uint flags, uint wait, out IntPtr result);

static string Text(IntPtr window) {
    var text = new StringBuilder(256);
    IntPtr length;
    SendMessageTimeout(window, 0x0D, (IntPtr)256, text, 2, 1000, out length); // WM_GETTEXT
    return text.ToString();
}
// The button that a person could press now, in a window with this title. Knows * as in file names.
public static IntPtr Find(string title, string button) {
    var pattern = "^" + System.Text.RegularExpressions.Regex.Escape(title).Replace("\\*", ".*") + "$";
    var found = IntPtr.Zero;
    EnumWindows((window, _) => {
        if (IsWindowVisible(window) && System.Text.RegularExpressions.Regex.IsMatch(Text(window), pattern))
            EnumChildWindows(window, (child, __) => {
                if (IsWindowVisible(child) && IsWindowEnabled(child) && Text(child).Replace("&", "") == button)
                    found = child;
                return found == IntPtr.Zero;
            }, IntPtr.Zero);
        return found == IntPtr.Zero;
    }, IntPtr.Zero);
    return found;
}
public static void Press(IntPtr button) { PostMessage(button, 0xF5, IntPtr.Zero, IntPtr.Zero); } // BM_CLICK
'@

function Save-Picture([string]$Name) {
    # Pictures only help to look at the pages later. No test depends on them.
    try {
        $area = [System.Windows.Forms.SystemInformation]::VirtualScreen
        $picture = [System.Drawing.Bitmap]::new($area.Width, $area.Height)
        $canvas = [System.Drawing.Graphics]::FromImage($picture)
        $canvas.CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
        $picture.Save("$Logs\$Name.png")
        $canvas.Dispose()
        $picture.Dispose()
    }
    catch { Write-Warning "No picture of ${Name}: $_" }
}
