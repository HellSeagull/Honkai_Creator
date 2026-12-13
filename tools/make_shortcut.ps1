# Creates "Honkai Creator.lnk" (in this project folder and in the Start menu), opening Honkai Creator, with the app icon and the
# program's taskbar ID, so it can be pinned to the taskbar or Start and the pin shows the right icon.
# Run again if the project folder moves:  powershell -ExecutionPolicy Bypass -File tools\make_shortcut.ps1
# Optional: -Icon C:\path\to\some.ico to use your own icon instead of icons\video_maker.ico.
param([string]$Icon = "")
$ErrorActionPreference = "Stop"
$here   = Split-Path -Parent $PSScriptRoot
$python = Join-Path $here ".venv\Scripts\pythonw.exe"
$script = Join-Path $here "main.py"
$icon   = if ($Icon) { $Icon } else { Join-Path $here "icons\video_maker.ico" }
$appId  = "HonkaiCreator.App"   # same as APP_ID in videomaker\theme.py
if (-not (Test-Path $python)) { throw "Python environment not found: $python (run Honkai Creator.bat once first)" }
if (-not (Test-Path $icon))   { throw "Icon not found: $icon (run tools\make_icon.py first)" }

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class LnkAppId {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PROPERTYKEY { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Explicit)]
    struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; [FieldOffset(16)] public IntPtr pad; }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint c); void GetAt(uint i, out PROPERTYKEY k);
        void GetValue(ref PROPERTYKEY k, out PROPVARIANT v); void SetValue(ref PROPERTYKEY k, ref PROPVARIANT v);
        void Commit();
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHGetPropertyStoreFromParsingName(string path, IntPtr bc, int flags, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IPropertyStore store);
    public static void Set(string lnk, string id) {
        Guid iid = typeof(IPropertyStore).GUID;
        IPropertyStore store;
        SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2 /* GPS_READWRITE */, ref iid, out store);
        PROPERTYKEY key = new PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        PROPVARIANT v = new PROPVARIANT { vt = 31 /* VT_LPWSTR */, p = Marshal.StringToCoTaskMemUni(id) };
        try { store.SetValue(ref key, ref v); store.Commit(); }
        finally { Marshal.FreeCoTaskMem(v.p); Marshal.ReleaseComObject(store); }
    }
}
'@

$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "Honkai Creator.lnk"
foreach ($lnk in @((Join-Path $here "Honkai Creator.lnk"), $startMenu)) {
    $sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $sc.TargetPath       = $python
    $sc.Arguments        = "`"$script`""          # the mode used last
    $sc.WorkingDirectory = $here
    $sc.IconLocation     = "$icon,0"
    $sc.Description      = "Honkai Creator"
    $sc.Save()
    [LnkAppId]::Set($lnk, $appId)
    Write-Output "Created $lnk"
}
