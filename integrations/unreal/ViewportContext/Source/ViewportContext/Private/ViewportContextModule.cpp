#include "ViewportContextModule.h"

#include "Modules/ModuleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/App.h"
#include "Algo/Reverse.h"
#include "Misc/EngineVersion.h"
#include "Misc/OutputDevice.h"
#include "Misc/ScopeLock.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformApplicationMisc.h"
#include "Async/Async.h"
#include "Logging/LogVerbosity.h"

#include "HttpServerModule.h"
#include "IHttpRouter.h"
#include "HttpPath.h"
#include "HttpServerRequest.h"
#include "HttpServerResponse.h"

#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Policies/CondensedJsonPrintPolicy.h"

#include "Editor.h"
#include "LevelEditorViewport.h"
#include "EditorViewportClient.h"
#include "Engine/Selection.h"
#include "EngineUtils.h"
#include "UnrealClient.h"
#include "Engine/World.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Brush.h"
#include "GameFramework/Info.h"
#include "GameFramework/WorldSettings.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PrimitiveComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/SkeletalMesh.h"
#include "Materials/MaterialInterface.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "CollisionQueryParams.h"

#include "ImageUtils.h"
#include "ImageCore.h"

#include "ContentBrowserModule.h"
#include "IContentBrowserSingleton.h"

DEFINE_LOG_CATEGORY_STATIC(LogViewportContext, Log, All);

#define VIEWPORT_CONTEXT_VERSION TEXT("0.1.0")

static TAutoConsoleVariable<int32> CVarViewportContextPort(
	TEXT("ViewportContext.Port"),
	30180,
	TEXT("Loopback port of the ViewportContext HTTP endpoint (read at editor start)."),
	ECVF_Default);

// ---------------------------------------------------------------------------------------------
// Output log ring buffer ("what does the engine say")
// ---------------------------------------------------------------------------------------------

class FViewportLogCapture : public FOutputDevice
{
public:
	static constexpr int32 MaxLines = 400;

	FViewportLogCapture()
	{
		if (GLog)
		{
			GLog->AddOutputDevice(this);
		}
	}

	virtual ~FViewportLogCapture() override
	{
		if (GLog)
		{
			GLog->RemoveOutputDevice(this);
		}
	}

	virtual void Serialize(const TCHAR* V, ELogVerbosity::Type Verbosity, const FName& Category) override
	{
		const ELogVerbosity::Type Level = (ELogVerbosity::Type)(Verbosity & ELogVerbosity::VerbosityMask);
		if (Level == ELogVerbosity::NoLogging || Level > ELogVerbosity::Log || V == nullptr)
		{
			return; // skip Verbose/VeryVerbose and SetColor noise
		}
		if (Category == LogViewportContext.GetCategoryName())
		{
			return;
		}

		FEntry Entry;
		Entry.Level = Level;
		Entry.Text = FString::Printf(TEXT("[%s] %s: %s"), ToString(Level), *Category.ToString(), V);
		if (Entry.Text.Len() > 600)
		{
			Entry.Text = Entry.Text.Left(600) + TEXT(" ...");
		}

		FScopeLock Lock(&Mutex);
		if (Lines.Num() < MaxLines)
		{
			Lines.Add(MoveTemp(Entry));
		}
		else
		{
			Lines[Head] = MoveTemp(Entry);
			Head = (Head + 1) % MaxLines;
		}
	}

	virtual bool CanBeUsedOnAnyThread() const override { return true; }
	virtual bool CanBeUsedOnMultipleThreads() const override { return true; }

	/** Newest last. MaxLevel = ELogVerbosity::Warning returns only warnings and errors. */
	TArray<FString> Tail(int32 Count, ELogVerbosity::Type MaxLevel) const
	{
		TArray<FString> Out;
		FScopeLock Lock(&Mutex);
		const int32 Num = Lines.Num();
		for (int32 i = Num - 1; i >= 0 && Out.Num() < Count; --i)
		{
			const FEntry& E = Lines[(Head + i) % Num];
			if (E.Level <= MaxLevel)
			{
				Out.Add(E.Text);
			}
		}
		Algo::Reverse(Out);
		return Out;
	}

private:
	struct FEntry
	{
		ELogVerbosity::Type Level = ELogVerbosity::Log;
		FString Text;
	};

	mutable FCriticalSection Mutex;
	TArray<FEntry> Lines;
	int32 Head = 0;
};

// ---------------------------------------------------------------------------------------------
// Viewport snapshot
// ---------------------------------------------------------------------------------------------

namespace ViewportContext
{
	struct FView
	{
		UWorld* World = nullptr;
		FViewport* Viewport = nullptr;
		FLevelEditorViewportClient* EditorClient = nullptr;
		APlayerController* PlayerController = nullptr;
		FVector Location = FVector::ZeroVector;
		FRotator Rotation = FRotator::ZeroRotator;
		float FOV = 90.f;
		bool bPIE = false;
		bool bPerspective = true;
		FIntPoint Size = FIntPoint::ZeroValue;

		double TanHalfH() const { return FMath::Tan(FMath::DegreesToRadians(FMath::Clamp(FOV, 1.f, 170.f) * 0.5)); }
		double Aspect() const { return Size.Y > 0 ? (double)Size.X / (double)Size.Y : 16.0 / 9.0; }
	};

	static bool Resolve(FView& Out)
	{
		if (!GEditor)
		{
			return false;
		}

		// Play In Editor: what the player camera sees
		if (UWorld* PlayWorld = GEditor->PlayWorld)
		{
			APlayerController* PC = PlayWorld->GetFirstPlayerController();
			if (PC && GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
			{
				PC->GetPlayerViewPoint(Out.Location, Out.Rotation);
				if (PC->PlayerCameraManager)
				{
					Out.FOV = PC->PlayerCameraManager->GetFOVAngle();
				}
				Out.World = PlayWorld;
				Out.Viewport = GEngine->GameViewport->Viewport;
				Out.PlayerController = PC;
				Out.bPIE = true;
				Out.Size = Out.Viewport->GetSizeXY();
				return true;
			}
		}

		// Editor: the focused level viewport, else the first perspective one
		FLevelEditorViewportClient* Best = nullptr;
		const FViewport* Active = GEditor->GetActiveViewport();
		for (FLevelEditorViewportClient* Client : GEditor->GetLevelViewportClients())
		{
			if (!Client || !Client->Viewport)
			{
				continue;
			}
			if (Client->Viewport == Active)
			{
				Best = Client;
				break;
			}
			if (!Best && Client->IsPerspective())
			{
				Best = Client;
			}
		}
		if (!Best && GCurrentLevelEditingViewportClient && GCurrentLevelEditingViewportClient->Viewport)
		{
			Best = GCurrentLevelEditingViewportClient;
		}
		if (!Best)
		{
			return false;
		}

		Out.EditorClient = Best;
		Out.Viewport = Best->Viewport;
		Out.World = Best->GetWorld();
		Out.Location = Best->GetViewLocation();
		Out.Rotation = Best->GetViewRotation();
		Out.FOV = Best->ViewFOV;
		Out.bPerspective = Best->IsPerspective();
		Out.Size = Out.Viewport->GetSizeXY();
		return Out.World != nullptr;
	}

	// ---- JSON helpers -----------------------------------------------------------------------

	static double R1(double V) { return FMath::RoundToDouble(V * 10.0) / 10.0; }
	static double R3(double V) { return FMath::RoundToDouble(V * 1000.0) / 1000.0; }

	static TArray<TSharedPtr<FJsonValue>> Vec(const FVector& V)
	{
		return { MakeShared<FJsonValueNumber>(R1(V.X)), MakeShared<FJsonValueNumber>(R1(V.Y)), MakeShared<FJsonValueNumber>(R1(V.Z)) };
	}

	static TArray<TSharedPtr<FJsonValue>> Rot(const FRotator& R)
	{
		return { MakeShared<FJsonValueNumber>(R1(R.Pitch)), MakeShared<FJsonValueNumber>(R1(R.Yaw)), MakeShared<FJsonValueNumber>(R1(R.Roll)) };
	}

	static FString JsonToString(const TSharedRef<FJsonObject>& Obj)
	{
		FString Out;
		TSharedRef<TJsonWriter<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>> Writer =
			TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Out);
		FJsonSerializer::Serialize(Obj, Writer);
		return Out;
	}

	static int32 IntParam(const TMap<FString, FString>& Q, const TCHAR* Key, int32 Default, int32 Min, int32 Max)
	{
		if (const FString* V = Q.Find(Key))
		{
			if (V->IsNumeric())
			{
				return FMath::Clamp(FCString::Atoi(**V), Min, Max);
			}
		}
		return Default;
	}

	// ---- Screen projection (no render-thread dependency) ------------------------------------

	/** Normalized screen position (0..1, origin top-left) and depth along the view axis. */
	static bool Project(const FView& View, const FVector& P, FVector2D& OutScreen, double& OutDepth)
	{
		const FVector Local = View.Rotation.UnrotateVector(P - View.Location); // X fwd, Y right, Z up
		OutDepth = Local.X;
		if (Local.X <= 1.0)
		{
			return false;
		}
		const double TanH = View.TanHalfH();
		const double TanV = TanH / View.Aspect();
		OutScreen.X = 0.5 + 0.5 * (Local.Y / Local.X) / TanH;
		OutScreen.Y = 0.5 - 0.5 * (Local.Z / Local.X) / TanV;
		return true;
	}

	static FString Region(const FVector2D& S)
	{
		const TCHAR* Row = S.Y < 1.0 / 3.0 ? TEXT("top") : (S.Y > 2.0 / 3.0 ? TEXT("bottom") : TEXT("middle"));
		const TCHAR* Col = S.X < 1.0 / 3.0 ? TEXT("left") : (S.X > 2.0 / 3.0 ? TEXT("right") : TEXT("center"));
		if (FCString::Strcmp(Row, TEXT("middle")) == 0 && FCString::Strcmp(Col, TEXT("center")) == 0)
		{
			return TEXT("center");
		}
		return FString::Printf(TEXT("%s-%s"), Row, Col);
	}

	// ---- Actor description ------------------------------------------------------------------

	static TSharedRef<FJsonObject> DescribeActor(AActor* Actor, const FView* View, bool bDetailed)
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetStringField(TEXT("label"), Actor->GetActorLabel(false));
		J->SetStringField(TEXT("name"), Actor->GetName());
		J->SetStringField(TEXT("class"), Actor->GetClass()->GetName());
		J->SetArrayField(TEXT("location"), Vec(Actor->GetActorLocation()));

		if (View)
		{
			J->SetNumberField(TEXT("distance_m"), R1(FVector::Dist(View->Location, Actor->GetActorLocation()) / 100.0));
		}

		if (!bDetailed)
		{
			return J;
		}

		J->SetArrayField(TEXT("rotation"), Rot(Actor->GetActorRotation()));
		const FVector Scale = Actor->GetActorScale3D();
		if (!Scale.Equals(FVector::OneVector))
		{
			J->SetArrayField(TEXT("scale"), Vec(Scale));
		}

		const FName Folder = Actor->GetFolderPath();
		if (!Folder.IsNone())
		{
			J->SetStringField(TEXT("folder"), Folder.ToString());
		}

		if (Actor->Tags.Num() > 0)
		{
			TArray<TSharedPtr<FJsonValue>> Tags;
			for (const FName& Tag : Actor->Tags)
			{
				Tags.Add(MakeShared<FJsonValueString>(Tag.ToString()));
			}
			J->SetArrayField(TEXT("tags"), Tags);
		}

		if (const UStaticMeshComponent* SMC = Actor->FindComponentByClass<UStaticMeshComponent>())
		{
			if (const UStaticMesh* Mesh = SMC->GetStaticMesh())
			{
				J->SetStringField(TEXT("static_mesh"), Mesh->GetPathName());
			}
		}
		if (const USkeletalMeshComponent* SKC = Actor->FindComponentByClass<USkeletalMeshComponent>())
		{
			if (const USkeletalMesh* Mesh = SKC->GetSkeletalMeshAsset())
			{
				J->SetStringField(TEXT("skeletal_mesh"), Mesh->GetPathName());
			}
		}
		if (const UPrimitiveComponent* Prim = Actor->FindComponentByClass<UPrimitiveComponent>())
		{
			TArray<TSharedPtr<FJsonValue>> Mats;
			const int32 NumMats = FMath::Min(Prim->GetNumMaterials(), 4);
			for (int32 i = 0; i < NumMats; ++i)
			{
				if (const UMaterialInterface* M = Prim->GetMaterial(i))
				{
					Mats.Add(MakeShared<FJsonValueString>(M->GetPathName()));
				}
			}
			if (Mats.Num() > 0)
			{
				J->SetArrayField(TEXT("materials"), Mats);
			}
		}

		FVector Origin, Extent;
		Actor->GetActorBounds(false, Origin, Extent, false);
		if (!Extent.IsNearlyZero())
		{
			J->SetArrayField(TEXT("size_cm"), Vec(Extent * 2.0));
		}

		if (View)
		{
			FVector2D Screen;
			double Depth = 0.0;
			if (Project(*View, Origin, Screen, Depth))
			{
				TSharedRef<FJsonObject> S = MakeShared<FJsonObject>();
				S->SetNumberField(TEXT("x"), R3(Screen.X));
				S->SetNumberField(TEXT("y"), R3(Screen.Y));
				S->SetStringField(TEXT("region"), Region(Screen));
				J->SetObjectField(TEXT("screen"), S);
			}
			else
			{
				J->SetStringField(TEXT("screen"), TEXT("behind_camera"));
			}
		}
		return J;
	}

	static AActor* ActorAtPixel(const FView& View, int32 X, int32 Y)
	{
		if (!View.EditorClient || !View.Viewport || X < 0 || Y < 0 || X >= View.Size.X || Y >= View.Size.Y)
		{
			return nullptr;
		}
		HHitProxy* Proxy = View.Viewport->GetHitProxy(X, Y);
		if (Proxy && Proxy->IsA(HActor::StaticGetType()))
		{
			return static_cast<HActor*>(Proxy)->Actor.Get();
		}
		return nullptr;
	}

	static TSharedRef<FJsonObject> LookTarget(const FView& View, double MaxTraceCm)
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		const FVector Start = View.Location;
		const FVector End = Start + View.Rotation.Vector() * MaxTraceCm;

		FCollisionQueryParams Params(FName(TEXT("ViewportContextLook")), /*bTraceComplex*/ true);
		Params.bReturnFaceIndex = true;
		Params.bReturnPhysicalMaterial = true;
		if (View.PlayerController && View.PlayerController->GetPawn())
		{
			Params.AddIgnoredActor(View.PlayerController->GetPawn());
		}

		FHitResult Hit;
		if (View.World->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params))
		{
			J->SetBoolField(TEXT("hit"), true);
			J->SetArrayField(TEXT("point"), Vec(Hit.ImpactPoint));
			J->SetArrayField(TEXT("normal"), Vec(Hit.ImpactNormal));
			J->SetNumberField(TEXT("distance_m"), R1(Hit.Distance / 100.0));
			if (AActor* HitActor = Hit.GetActor())
			{
				J->SetObjectField(TEXT("actor"), DescribeActor(HitActor, &View, true));
			}
			if (UPrimitiveComponent* Comp = Hit.GetComponent())
			{
				J->SetStringField(TEXT("component"), Comp->GetName());
				if (Hit.FaceIndex >= 0)
				{
					int32 Section = INDEX_NONE;
					if (UMaterialInterface* Mat = Comp->GetMaterialFromCollisionFaceIndex(Hit.FaceIndex, Section))
					{
						J->SetStringField(TEXT("material"), Mat->GetPathName());
					}
				}
			}
			if (Hit.PhysMaterial.IsValid())
			{
				J->SetStringField(TEXT("physical_material"), Hit.PhysMaterial->GetName());
			}
		}
		else
		{
			J->SetBoolField(TEXT("hit"), false);
			J->SetNumberField(TEXT("trace_length_m"), R1(MaxTraceCm / 100.0));
		}

		// Editor: the hit proxy also finds actors without collision (what a click on the crosshair would select)
		if (AActor* ProxyActor = ActorAtPixel(View, View.Size.X / 2, View.Size.Y / 2))
		{
			if (ProxyActor != Hit.GetActor())
			{
				J->SetObjectField(TEXT("pick_actor"), DescribeActor(ProxyActor, &View, true));
			}
		}
		return J;
	}

	struct FVisible
	{
		AActor* Actor = nullptr;
		double ScreenSize = 0.0;
	};

	static TArray<TSharedPtr<FJsonValue>> VisibleActors(const FView& View, int32 MaxActors, double MaxDistanceCm)
	{
		TArray<FVisible> Found;
		const double TanH = View.TanHalfH();
		const double TanV = TanH / View.Aspect();

		for (TActorIterator<AActor> It(View.World); It; ++It)
		{
			AActor* Actor = *It;
			if (!IsValid(Actor) || Actor->IsA<AWorldSettings>() || Actor->IsA<AInfo>() || Actor->IsA<ABrush>())
			{
				continue;
			}
			if (View.bPIE ? Actor->IsHidden() : Actor->IsHiddenEd())
			{
				continue;
			}
			if (View.PlayerController && Actor == View.PlayerController->GetPawn())
			{
				continue;
			}

			FVector Origin, Extent;
			Actor->GetActorBounds(false, Origin, Extent, false);
			if (Extent.IsNearlyZero())
			{
				Origin = Actor->GetActorLocation();
				Extent = FVector(25.0);
			}
			if (FBox(Origin - Extent, Origin + Extent).IsInsideOrOn(View.Location))
			{
				continue; // camera inside (landscape, sky, volumes): not "something you look at"
			}

			const double Radius = Extent.Size();
			const FVector Local = View.Rotation.UnrotateVector(Origin - View.Location);
			if (Local.X + Radius <= 0.0 || Local.Size() - Radius > MaxDistanceCm)
			{
				continue;
			}

			const double Depth = FMath::Max(Local.X, 1.0);
			const double MarginX = Radius / (Depth * TanH);
			const double MarginY = Radius / (Depth * TanV);
			if (FMath::Abs(Local.Y / Depth) / TanH > 1.0 + MarginX || FMath::Abs(Local.Z / Depth) / TanV > 1.0 + MarginY)
			{
				continue;
			}

			Found.Add({ Actor, FMath::Min(1.0, Radius / (Depth * TanH)) });
		}

		Found.Sort([](const FVisible& A, const FVisible& B) { return A.ScreenSize > B.ScreenSize; });

		TArray<TSharedPtr<FJsonValue>> Out;
		for (int32 i = 0; i < Found.Num() && i < MaxActors; ++i)
		{
			TSharedRef<FJsonObject> J = DescribeActor(Found[i].Actor, &View, false);
			J->SetNumberField(TEXT("screen_size"), R3(Found[i].ScreenSize));

			FVector Origin, Extent;
			Found[i].Actor->GetActorBounds(false, Origin, Extent, false);
			FVector2D Screen;
			double Depth = 0.0;
			if (Project(View, Extent.IsNearlyZero() ? Found[i].Actor->GetActorLocation() : Origin, Screen, Depth))
			{
				J->SetStringField(TEXT("region"), Region(Screen));
			}
			J->SetBoolField(TEXT("rendered_recently"), Found[i].Actor->WasRecentlyRendered(0.5f));
			Out.Add(MakeShared<FJsonValueObject>(J));
		}
		return Out;
	}

	static TSharedRef<FJsonObject> BuildContext(const TMap<FString, FString>& Query, const FViewportLogCapture* Log)
	{
		TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
		FView View;
		if (!Resolve(View))
		{
			Root->SetBoolField(TEXT("ok"), false);
			Root->SetStringField(TEXT("error"), TEXT("No level viewport or PIE session found."));
			return Root;
		}

		const int32 MaxActors = IntParam(Query, TEXT("actors"), 25, 0, 200);
		const int32 LogLines = IntParam(Query, TEXT("log"), 15, 0, 200);
		const double MaxDistanceCm = IntParam(Query, TEXT("maxdist_m"), 300, 1, 100000) * 100.0;
		const double TraceCm = IntParam(Query, TEXT("trace_m"), 2000, 1, 100000) * 100.0;

		Root->SetBoolField(TEXT("ok"), true);
		Root->SetStringField(TEXT("mode"), View.bPIE ? TEXT("pie") : TEXT("editor"));
		Root->SetStringField(TEXT("map"), View.World->GetMapName());
		Root->SetStringField(TEXT("units"), TEXT("location/size in cm (UE units), distance in m; X forward, Y right, Z up; screen 0..1 from top-left"));

		TSharedRef<FJsonObject> Cam = MakeShared<FJsonObject>();
		Cam->SetArrayField(TEXT("location"), Vec(View.Location));
		Cam->SetArrayField(TEXT("rotation_pyr"), Rot(View.Rotation));
		Cam->SetArrayField(TEXT("forward"), TArray<TSharedPtr<FJsonValue>>{
			MakeShared<FJsonValueNumber>(R3(View.Rotation.Vector().X)),
			MakeShared<FJsonValueNumber>(R3(View.Rotation.Vector().Y)),
			MakeShared<FJsonValueNumber>(R3(View.Rotation.Vector().Z)) });
		Cam->SetNumberField(TEXT("fov"), R1(View.FOV));
		Cam->SetBoolField(TEXT("perspective"), View.bPerspective);
		Cam->SetArrayField(TEXT("viewport_px"), TArray<TSharedPtr<FJsonValue>>{ MakeShared<FJsonValueNumber>(View.Size.X), MakeShared<FJsonValueNumber>(View.Size.Y) });
		if (View.EditorClient)
		{
			Cam->SetBoolField(TEXT("realtime"), View.EditorClient->IsRealtime());
		}
		Root->SetObjectField(TEXT("camera"), Cam);

		if (View.bPerspective)
		{
			Root->SetObjectField(TEXT("look_at"), LookTarget(View, TraceCm));
		}

		// Editor cursor: what the mouse was last over inside the viewport
		if (View.EditorClient && View.Viewport)
		{
			const int32 MX = View.Viewport->GetMouseX();
			const int32 MY = View.Viewport->GetMouseY();
			if (MX >= 0 && MY >= 0 && MX < View.Size.X && MY < View.Size.Y)
			{
				TSharedRef<FJsonObject> Cursor = MakeShared<FJsonObject>();
				const FVector2D CursorScreen((double)MX / FMath::Max(1, View.Size.X), (double)MY / FMath::Max(1, View.Size.Y));
				Cursor->SetNumberField(TEXT("x"), R3(CursorScreen.X));
				Cursor->SetNumberField(TEXT("y"), R3(CursorScreen.Y));
				Cursor->SetStringField(TEXT("region"), Region(CursorScreen));
				if (AActor* Under = ActorAtPixel(View, MX, MY))
				{
					Cursor->SetObjectField(TEXT("actor"), DescribeActor(Under, &View, true));
				}
				Root->SetObjectField(TEXT("cursor"), Cursor);
			}
		}

		// Selection (outliner / viewport)
		TArray<TSharedPtr<FJsonValue>> Selected;
		if (USelection* Sel = GEditor->GetSelectedActors())
		{
			for (FSelectionIterator It(*Sel); It; ++It)
			{
				if (AActor* Actor = Cast<AActor>(*It))
				{
					Selected.Add(MakeShared<FJsonValueObject>(DescribeActor(Actor, &View, true)));
					if (Selected.Num() >= 20)
					{
						break;
					}
				}
			}
		}
		Root->SetArrayField(TEXT("selected_actors"), Selected);

		// Content Browser selection
		if (FModuleManager::Get().IsModuleLoaded(TEXT("ContentBrowser")))
		{
			TArray<FAssetData> Assets;
			FModuleManager::GetModuleChecked<FContentBrowserModule>(TEXT("ContentBrowser")).Get().GetSelectedAssets(Assets);
			TArray<TSharedPtr<FJsonValue>> AssetValues;
			for (int32 i = 0; i < Assets.Num() && i < 20; ++i)
			{
				TSharedRef<FJsonObject> A = MakeShared<FJsonObject>();
				A->SetStringField(TEXT("path"), Assets[i].GetObjectPathString());
				A->SetStringField(TEXT("class"), Assets[i].AssetClassPath.GetAssetName().ToString());
				AssetValues.Add(MakeShared<FJsonValueObject>(A));
			}
			if (AssetValues.Num() > 0)
			{
				Root->SetArrayField(TEXT("selected_assets"), AssetValues);
			}
		}

		if (MaxActors > 0)
		{
			Root->SetArrayField(TEXT("visible_actors"), VisibleActors(View, MaxActors, MaxDistanceCm));
		}

		if (Log && LogLines > 0)
		{
			TArray<TSharedPtr<FJsonValue>> LogValues;
			for (const FString& Line : Log->Tail(LogLines, ELogVerbosity::Warning))
			{
				LogValues.Add(MakeShared<FJsonValueString>(Line));
			}
			Root->SetArrayField(TEXT("recent_warnings"), LogValues);
		}
		return Root;
	}

	static TUniquePtr<FHttpServerResponse> JsonResponse(const TSharedRef<FJsonObject>& Obj)
	{
		TUniquePtr<FHttpServerResponse> Response = FHttpServerResponse::Create(JsonToString(Obj), TEXT("application/json; charset=utf-8"));
		Response->Headers.Add(TEXT("Cache-Control"), TArray<FString>{ TEXT("no-store") });
		return Response;
	}

	static TUniquePtr<FHttpServerResponse> Screenshot(const TMap<FString, FString>& Query)
	{
		FView View;
		if (!Resolve(View) || !View.Viewport || View.Size.X <= 0 || View.Size.Y <= 0)
		{
			return FHttpServerResponse::Error(EHttpServerResponseCodes::NotFound, TEXT("no_viewport"), TEXT("No level viewport or PIE session found."));
		}

		TArray<FColor> Pixels;
		if (!View.Viewport->ReadPixels(Pixels) || Pixels.Num() != View.Size.X * View.Size.Y)
		{
			return FHttpServerResponse::Error(EHttpServerResponseCodes::ServerError, TEXT("read_failed"), TEXT("Viewport ReadPixels failed (viewport hidden or minimized?)."));
		}
		for (FColor& C : Pixels)
		{
			C.A = 255;
		}

		int32 Width = View.Size.X;
		int32 Height = View.Size.Y;
		const int32 MaxWidth = IntParam(Query, TEXT("width"), 1280, 64, 7680);
		if (Width > MaxWidth)
		{
			const int32 NewHeight = FMath::Max(1, FMath::RoundToInt((double)Height * MaxWidth / Width));
			TArray<FColor> Resized;
			FImageUtils::ImageResize(Width, Height, Pixels, MaxWidth, NewHeight, Resized, false, true);
			Pixels = MoveTemp(Resized);
			Width = MaxWidth;
			Height = NewHeight;
		}

		const FString* FormatParam = Query.Find(TEXT("format"));
		const bool bPng = FormatParam && FormatParam->Equals(TEXT("png"), ESearchCase::IgnoreCase);
		const int32 Quality = IntParam(Query, TEXT("quality"), 80, 10, 100);

		TArray64<uint8> Compressed;
		const FImageView ImageView(Pixels.GetData(), Width, Height, EGammaSpace::sRGB);
		if (!FImageUtils::CompressImage(Compressed, bPng ? TEXT("png") : TEXT("jpg"), ImageView, bPng ? 0 : Quality))
		{
			return FHttpServerResponse::Error(EHttpServerResponseCodes::ServerError, TEXT("encode_failed"), TEXT("Image compression failed."));
		}

		TArray<uint8> Bytes(Compressed.GetData(), (int32)Compressed.Num());
		TUniquePtr<FHttpServerResponse> Response = FHttpServerResponse::Create(MoveTemp(Bytes), bPng ? TEXT("image/png") : TEXT("image/jpeg"));
		Response->Headers.Add(TEXT("Cache-Control"), TArray<FString>{ TEXT("no-store") });
		Response->Headers.Add(TEXT("X-Viewport-Mode"), TArray<FString>{ FString(View.bPIE ? TEXT("pie") : TEXT("editor")) });
		Response->Headers.Add(TEXT("X-Viewport-Size"), TArray<FString>{ FString::Printf(TEXT("%dx%d"), View.Size.X, View.Size.Y) });
		return Response;
	}

	/** Runs Fn on the game thread (the HTTP server ticks there already; this is only a safety net). */
	static bool Dispatch(const FHttpResultCallback& OnComplete, TFunction<TUniquePtr<FHttpServerResponse>()> Fn)
	{
		if (IsInGameThread())
		{
			OnComplete(Fn());
		}
		else
		{
			AsyncTask(ENamedThreads::GameThread, [OnComplete, Fn = MoveTemp(Fn)]() { OnComplete(Fn()); });
		}
		return true;
	}
}

// ---------------------------------------------------------------------------------------------
// Module
// ---------------------------------------------------------------------------------------------

void FViewportContextModule::StartupModule()
{
	using namespace ViewportContext;

	LogCapture = MakeUnique<FViewportLogCapture>();

	int32 Port = CVarViewportContextPort.GetValueOnGameThread();
	FParse::Value(FCommandLine::Get(), TEXT("ViewportContextPort="), Port);
	if (Port <= 0 || Port > 65535)
	{
		UE_LOG(LogViewportContext, Warning, TEXT("ViewportContext disabled (port %d)."), Port);
		return;
	}

	FHttpServerModule& Http = FHttpServerModule::Get();
	Http.SetListenerBindAddress((uint32)Port, TEXT("127.0.0.1")); // loopback only, whatever the ini says
	Router = Http.GetHttpRouter((uint32)Port, /*bFailOnBindFailure*/ true);
	if (!Router.IsValid())
	{
		UE_LOG(LogViewportContext, Error, TEXT("ViewportContext: could not bind 127.0.0.1:%d (port in use? set -ViewportContextPort=)."), Port);
		return;
	}
	BoundPort = (uint32)Port;
	const FViewportLogCapture* Log = LogCapture.Get();

	Routes.Add(Router->BindRoute(FHttpPath(TEXT("/viewport/health")), EHttpServerRequestVerbs::VERB_GET,
		FHttpRequestHandler::CreateLambda([Port](const FHttpServerRequest&, const FHttpResultCallback& OnComplete)
		{
			return Dispatch(OnComplete, [Port]()
			{
				TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
				J->SetBoolField(TEXT("ok"), true);
				J->SetStringField(TEXT("plugin"), TEXT("ViewportContext"));
				J->SetStringField(TEXT("version"), VIEWPORT_CONTEXT_VERSION);
				J->SetStringField(TEXT("engine"), FEngineVersion::Current().ToString());
				J->SetNumberField(TEXT("port"), Port);
				J->SetStringField(TEXT("project"), FApp::GetProjectName());
				J->SetBoolField(TEXT("pie"), GEditor && GEditor->PlayWorld != nullptr);
				return JsonResponse(J);
			});
		})));

	Routes.Add(Router->BindRoute(FHttpPath(TEXT("/viewport/context")), EHttpServerRequestVerbs::VERB_GET,
		FHttpRequestHandler::CreateLambda([Log](const FHttpServerRequest& Request, const FHttpResultCallback& OnComplete)
		{
			TMap<FString, FString> Query = Request.QueryParams;
			return Dispatch(OnComplete, [Query, Log]() { return JsonResponse(BuildContext(Query, Log)); });
		})));

	Routes.Add(Router->BindRoute(FHttpPath(TEXT("/viewport/screenshot")), EHttpServerRequestVerbs::VERB_GET,
		FHttpRequestHandler::CreateLambda([](const FHttpServerRequest& Request, const FHttpResultCallback& OnComplete)
		{
			TMap<FString, FString> Query = Request.QueryParams;
			return Dispatch(OnComplete, [Query]() { return Screenshot(Query); });
		})));

	Routes.Add(Router->BindRoute(FHttpPath(TEXT("/viewport/log")), EHttpServerRequestVerbs::VERB_GET,
		FHttpRequestHandler::CreateLambda([Log](const FHttpServerRequest& Request, const FHttpResultCallback& OnComplete)
		{
			TMap<FString, FString> Query = Request.QueryParams;
			return Dispatch(OnComplete, [Query, Log]()
			{
				const int32 Lines = IntParam(Query, TEXT("lines"), 100, 1, FViewportLogCapture::MaxLines);
				const FString* Level = Query.Find(TEXT("level"));
				const ELogVerbosity::Type MaxLevel = (Level && Level->Equals(TEXT("warning"), ESearchCase::IgnoreCase))
					? ELogVerbosity::Warning
					: (Level && Level->Equals(TEXT("error"), ESearchCase::IgnoreCase)) ? ELogVerbosity::Error : ELogVerbosity::Log;

				TArray<TSharedPtr<FJsonValue>> Values;
				for (const FString& Line : Log->Tail(Lines, MaxLevel))
				{
					Values.Add(MakeShared<FJsonValueString>(Line));
				}
				TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
				J->SetBoolField(TEXT("ok"), true);
				J->SetArrayField(TEXT("lines"), Values);
				return JsonResponse(J);
			});
		})));

	Http.StartAllListeners();

	CopyCommand = IConsoleManager::Get().RegisterConsoleCommand(
		TEXT("ViewportContext.Copy"),
		TEXT("Copies the current viewport context (JSON) to the clipboard, e.g. to paste into a web chat."),
		FConsoleCommandDelegate::CreateLambda([Log]()
		{
			TMap<FString, FString> Query;
			Query.Add(TEXT("actors"), TEXT("15"));
			Query.Add(TEXT("log"), TEXT("5"));
			FPlatformApplicationMisc::ClipboardCopy(*JsonToString(BuildContext(Query, Log)));
			UE_LOG(LogViewportContext, Display, TEXT("Viewport context copied to clipboard."));
		}),
		ECVF_Default);

	UE_LOG(LogViewportContext, Display, TEXT("ViewportContext %s listening on http://127.0.0.1:%d/viewport/"), VIEWPORT_CONTEXT_VERSION, Port);
}

void FViewportContextModule::ShutdownModule()
{
	if (CopyCommand)
	{
		IConsoleManager::Get().UnregisterConsoleObject(CopyCommand);
		CopyCommand = nullptr;
	}
	if (Router.IsValid())
	{
		for (const FHttpRouteHandle& Route : Routes)
		{
			Router->UnbindRoute(Route);
		}
	}
	Routes.Reset();
	Router.Reset();
	LogCapture.Reset(); // removes itself from GLog
}

IMPLEMENT_MODULE(FViewportContextModule, ViewportContext)
