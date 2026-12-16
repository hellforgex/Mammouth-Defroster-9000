using UnrealBuildTool;

public class ViewportContext : ModuleRules
{
	public ViewportContext(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "Core" });

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"CoreUObject",
			"Engine",
			"UnrealEd",
			"Slate",
			"SlateCore",
			"InputCore",
			"HTTPServer",
			"Json",
			"ImageCore",
			"ApplicationCore",
			"ContentBrowser",
		});
	}
}
