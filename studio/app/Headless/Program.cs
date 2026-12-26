// The same server without a window: for tests and for development in a browser.
await using var server = new MotronicApp.Server(args.Length > 0 ? int.Parse(args[0]) : 0);
await server.StartAsync();
Console.WriteLine(server.Url);
await server.Stopped(); // SIGTERM ends the host, and with it the virtual ECU process
