from textual_serve.server import Server

CMD = 'python -m agent.tui --apply --cloud-nemotron-ultra'
server = Server(CMD, host="localhost", port=8000)
server.serve()
