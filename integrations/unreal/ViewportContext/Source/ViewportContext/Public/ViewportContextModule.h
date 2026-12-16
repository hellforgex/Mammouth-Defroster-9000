#pragma once

#include "CoreMinimal.h"
#include "Modules/ModuleInterface.h"
#include "HttpRouteHandle.h"

class IHttpRouter;
class FViewportLogCapture;
class IConsoleObject;

/**
 * Editor module that serves the active viewport state on http://127.0.0.1:<port>/viewport/...
 *
 *   GET /viewport/health                      plugin + engine info
 *   GET /viewport/context?actors=25&log=20    camera, look target, cursor target, visible actors, selection, log tail
 *   GET /viewport/screenshot?width=1280&format=jpg&quality=80
 *   GET /viewport/log?lines=100&level=warning
 *
 * Port: -ViewportContextPort=<n> on the command line, else ViewportContext.Port in [SystemSettings], default 30180.
 * Console: ViewportContext.Copy copies the compact context JSON to the clipboard (for any web chat).
 */
class FViewportContextModule : public IModuleInterface
{
public:
	virtual void StartupModule() override;
	virtual void ShutdownModule() override;

private:
	TSharedPtr<IHttpRouter> Router;
	TArray<FHttpRouteHandle> Routes;
	TUniquePtr<FViewportLogCapture> LogCapture;
	IConsoleObject* CopyCommand = nullptr;
	uint32 BoundPort = 0;
};
