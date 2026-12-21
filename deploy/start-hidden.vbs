' Starts the portal, the tunnel and the workers.dev address updater in the background with no windows. A copy lives in the Startup folder.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.Run """" & dir & "\run-portal.cmd""", 0, False
WScript.Sleep 5000
sh.Run """" & dir & "\run-tunnel.cmd""", 0, False
sh.Run """" & dir & "\run-publish.cmd""", 0, False
