@echo off
set FLEX=%LOCALAPPDATA%\Temp\opencode\apache-flex-sdk
call "%FLEX%\bin\mxmlc.bat" -load-config=flex-config.xml -omit-trace-statements=false -debug=true -compiler.source-path=. -output=..\test_poder_raw.swf TestPoder.as
