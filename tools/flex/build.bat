@echo off
set FLEX=%LOCALAPPDATA%\Temp\opencode\apache-flex-sdk
call "%FLEX%\bin\mxmlc.bat" -load-config=flex-config.xml -omit-trace-statements=false -debug=true -compiler.source-path=..\..\CONTENIDO\launcher -output=..\launcher_raw.swf ..\..\CONTENIDO\launcher\CrashPollitoLauncher.as
