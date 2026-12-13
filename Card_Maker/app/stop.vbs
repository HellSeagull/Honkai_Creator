' Stops the Card Maker HSR background server.
On Error Resume Next
Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
http.Open "POST", "http://localhost:8765/api/quit", False
http.Send
