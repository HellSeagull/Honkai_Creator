# Creates "Template Generator.lnk" (in this project folder and in the Start menu) with the
# Nirvana icon and the program's taskbar ID, so it can be pinned to the taskbar or Start.
# Run again if the project folder or GIMP moves:  powershell -ExecutionPolicy Bypass -File tools\make_shortcut.ps1
$ErrorActionPreference = "Stop"
$here   = Split-Path -Parent $PSScriptRoot
$python = "C:\Program Files\GIMP 3\bin\pythonw.exe"
$script = Join-Path $here "template_gui.py"
$icon   = Join-Path $here "icons\template_generator.ico"
$appId  = "TemplateGenerator.App"   # same as APP_ID in template_gui.py
if (-not (Test-Path $python)) { throw "GIMP 3 was not found: $python" }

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

$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "Template Generator.lnk"
foreach ($lnk in @((Join-Path $here "Template Generator.lnk"), $startMenu)) {
    $sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $sc.TargetPath       = $python
    $sc.Arguments        = "`"$script`""
    $sc.WorkingDirectory = $here
    $sc.IconLocation     = "$icon,0"
    $sc.Description      = "Template Generator"
    $sc.Save()
    [LnkAppId]::Set($lnk, $appId)
    Write-Output "Created $lnk"
}
