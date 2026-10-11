Sub ProcessData()
    Dim ws As Worksheet
    Dim lastRow As Long
    Dim i As Integer
    
    Set ws = ThisWorkbook.Sheets("Data")
    lastRow = ws.Cells(ws.Rows.Count, 1).End(xlUp).Row
    
    For i = 2 To lastRow
        If ws.Cells(i, 1).Value = "active" Then
            ws.Cells(i, 5).Value = ws.Cells(i, 2).Value * ws.Cells(i, 3).Value
        End If
    Next i
    
    MsgBox "Done"
End Sub