// P05 NetCostLab (showcase) - ANCLShowcaseView.

#include "NCLShowcaseView.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "NCLDrone.h"
#include "NCLGameState.h"
#include "NCLLog.h"
#include "NCLPlayerAvatar.h"
#include "NCLPlayerController.h"
#include "NCLProp.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(NCLShowcaseView)

namespace NCLShowcase
{
	/** The avatars' ground speed (NCLWorkloadSubsystem.cpp, AvatarSpeed): the run animation's play rate follows it. */
	constexpr float AvatarSpeed = 300.0f;
	/** Position-error samples are kept this long for the live medians, and the medians are recomputed this often. */
	constexpr double ErrorWindowSeconds = 2.0;
	constexpr double HudIntervalSeconds = 0.25;
	/** Keys of the on-screen status lines (any fixed numbers; a key replaces its own line). */
	constexpr int32 HudKeyBase = 0x0C5000;

	float Median(TArray<float>& Values)
	{
		if (Values.IsEmpty())
		{
			return -1.f;
		}
		Values.Sort();       // a few thousand values, four times a second
		return Values[Values.Num() / 2];
	}

	FString Cm(float Value)
	{
		return Value < 0.f ? FString(TEXT("-")) : FString::Printf(TEXT("%.0f cm"), Value);
	}

	FString ConfigText(const FString& Config)
	{
		if (Config == TEXT("C1")) { return TEXT("C1: legacy (generic) replication"); }
		if (Config == TEXT("C4")) { return TEXT("C4: Iris, default sphere prioritiser"); }
		if (Config == TEXT("C5")) { return TEXT("C5: Iris + gameplay-aware prioritiser"); }
		return Config.IsEmpty() ? FString(TEXT("configuration not given")) : Config;
	}
}

ANCLShowcaseView::ANCLShowcaseView()
{
	PrimaryActorTick.bCanEverTick = true;
	// After the world's actors and the replication of this frame, so the dressing shows this frame's positions.
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;

	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);     // the follow camera moves the actor
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(RootComponent);

	Crates = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Crates"));
	Crates->SetupAttachment(RootComponent);
	Crates->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Crates->SetUsingAbsoluteLocation(true);      // instance transforms are world transforms, wherever the actor goes
	Crates->SetUsingAbsoluteRotation(true);
	Crates->SetUsingAbsoluteScale(true);

	Lamps = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Lamps"));
	Lamps->SetupAttachment(RootComponent);
	Lamps->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Lamps->SetUsingAbsoluteLocation(true);
	Lamps->SetUsingAbsoluteRotation(true);
	Lamps->SetUsingAbsoluteScale(true);
	Lamps->SetCastShadow(false);
	Lamps->SetNumCustomDataFloats(1);

	// Purely local: nothing of this actor is sent over the network.
	bReplicates = false;
}

FString ANCLShowcaseView::MakePlanJson(int32 InSeed, int32 NumDrones, int32 NumProps, int32 NumAvatars)
{
	UNCLWorkloadSubsystem::FSettings Settings;
	Settings.Seed = InSeed;
	Settings.NumDrones = NumDrones;
	Settings.NumProps = NumProps;
	const UNCLWorkloadSubsystem::FPlan Plan = UNCLWorkloadSubsystem::MakePlan(Settings);

	auto LoopText = [](const UNCLWorkloadSubsystem::FLoop& Loop)
	{
		return FString::Printf(TEXT("[%.1f,%.1f,%.1f,%.3f,%.6f,%.6f]"), Loop.Center.X, Loop.Center.Y, Loop.Center.Z,
			Loop.Radius, Loop.AngularSpeed, Loop.Phase);
	};
	FString Json = FString::Printf(TEXT("{\"hash\":%u,\"loop_fields\":[\"cx\",\"cy\",\"cz\",\"radius\",\"angular_speed\",\"phase\"],\"drones\":["), Plan.Hash);
	for (int32 Index = 0; Index < Plan.DroneLoops.Num(); ++Index)
	{
		Json += (Index ? TEXT(",") : TEXT("")) + LoopText(Plan.DroneLoops[Index]);
	}
	Json += TEXT("],\"avatars\":[");
	for (int32 Slot = 0; Slot < NumAvatars; ++Slot)
	{
		Json += (Slot ? TEXT(",") : TEXT("")) + LoopText(UNCLWorkloadSubsystem::MakeAvatarLoop(InSeed, Slot));
	}
	Json += TEXT("],\"props\":[");
	for (int32 Index = 0; Index < Plan.PropPositions.Num(); ++Index)
	{
		const FVector& P = Plan.PropPositions[Index];
		Json += FString::Printf(TEXT("%s[%.1f,%.1f]"), Index ? TEXT(",") : TEXT(""), P.X, P.Y);
	}
	return Json + TEXT("]}");
}

void ANCLShowcaseView::BeginPlay()
{
	Super::BeginPlay();

	const ENetMode NetMode = GetNetMode();
	// A dedicated server renders nothing: the view stays idle there (and costs nothing beyond its existence).
	bActive = NetMode != NM_DedicatedServer;
	bStandalone = NetMode == NM_Standalone;
	if (!bActive)
	{
		SetActorTickEnabled(false);
		return;
	}

	const TCHAR* CommandLine = FCommandLine::Get();
	bHud = FParse::Param(CommandLine, TEXT("NCLShowcaseHud"));
	// The camera always follows (it costs nothing); it becomes the view target on a client, or with -NCLShowcaseFollowCam.
	// A Level Sequence can instead cut to this actor (its camera cut track binds it), so the cut decides the view there.
	bTakeView = NetMode == NM_Client || FParse::Param(CommandLine, TEXT("NCLShowcaseFollowCam"));
	FParse::Value(CommandLine, TEXT("NCLConfig="), ConfigLabel);
	if (bStandalone)
	{
		FParse::Value(CommandLine, TEXT("NCLShowcaseStandIns="), StandIns);
		StandIns = FMath::Clamp(StandIns, 0, 7);
	}
	FParse::Value(CommandLine, TEXT("NCLCamRadius="), CamRadius);
	FParse::Value(CommandLine, TEXT("NCLCamHeight="), CamHeight);
	FParse::Value(CommandLine, TEXT("NCLCamSpeed="), CamSpeed);
	FParse::Value(CommandLine, TEXT("NCLCamStart="), CamStart);
	FParse::Value(CommandLine, TEXT("NCLCamFOV="), CamFOV);
	Camera->SetFieldOfView(CamFOV);

	// The props: the seeded plan's positions, the same ones the server spawns its props at (the client's workload
	// subsystem read the same -NCLSeed/-NCLProps defaults as the server; the run info confirms the hash later).
	UNCLWorkloadSubsystem::FSettings Settings;
	if (const UNCLWorkloadSubsystem* Workload = GetWorld()->GetSubsystem<UNCLWorkloadSubsystem>())
	{
		Settings = Workload->GetSettings();
	}
	Seed = Settings.Seed;
	const UNCLWorkloadSubsystem::FPlan Plan = UNCLWorkloadSubsystem::MakePlan(Settings);
	if (CrateMesh && LampMesh)
	{
		Crates->SetStaticMesh(CrateMesh);
		Lamps->SetStaticMesh(LampMesh);
		if (LampMaterial)
		{
			Lamps->SetMaterial(0, LampMaterial);
		}
		// Each crate stands on the ground (Z = 0) centred on its prop, turned by a yaw drawn from the prop's index.
		const FBox Box = CrateMesh->GetBoundingBox();
		const FVector Pivot = FVector(Box.GetCenter().X, Box.GetCenter().Y, Box.Min.Z) * CrateScale;
		TArray<FTransform> CrateTransforms;
		TArray<FTransform> LampTransforms;
		for (int32 Index = 0; Index < Plan.PropPositions.Num(); ++Index)
		{
			const FVector Ground(Plan.PropPositions[Index].X, Plan.PropPositions[Index].Y, 0.0);
			const FRotator Yaw(0.0, FRandomStream(Index * 7919 + 13).FRandRange(0.0, 360.0), 0.0);
			CrateTransforms.Add(FTransform(Yaw, Ground - Yaw.RotateVector(Pivot), FVector(CrateScale)));
			LampTransforms.Add(FTransform(FRotator::ZeroRotator, Ground + FVector(0.0, 0.0, (Box.Max.Z - Box.Min.Z) * CrateScale + LampHeight),
				FVector(LampScale)));
		}
		Crates->AddInstances(CrateTransforms, false, true);
		Lamps->AddInstances(LampTransforms, false, true);
		PropCrcs.Init(0, Plan.PropPositions.Num());
		PropFlashTimes.Init(-1000.0, Plan.PropPositions.Num());
		LampLevels.Init(0.f, Plan.PropPositions.Num());
		for (int32 Index = 0; Index < LampLevels.Num(); ++Index)
		{
			Lamps->SetCustomDataValue(Index, 0, 0.f);
		}
		Lamps->MarkRenderStateDirty();
	}
	UE_LOG(LogNetCostLab, Display, TEXT("NCL showcase: view active (netmode %d, %d props, camera %s, hud %s)"),
		static_cast<int32>(NetMode), Plan.PropPositions.Num(), bTakeView ? TEXT("on") : TEXT("off"), bHud ? TEXT("on") : TEXT("off"));
}

void ANCLShowcaseView::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bActive)
	{
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (!bStandalone && !bTruthReady && !bTruthFailed)
	{
		PrepareTruth();
	}
	if (StandIns > 0 && !bStandInsAdded)
	{
		AddStandIns();
	}
	DressDrones(Now);
	DressAvatars();
	UpdateProps(Now);
	UpdateCamera(Now);
	if (bHud && !bStandalone)
	{
		UpdateTruthAndHud(Now);
	}
}

int32 ANCLShowcaseView::GetOwnSlot() const
{
	const ANCLPlayerController* Controller = Cast<ANCLPlayerController>(GetWorld()->GetFirstPlayerController());
	return Controller ? Controller->GetPlayerSlot() : -1;
}

const ANCLPlayerAvatar* ANCLShowcaseView::FindOwnAvatar() const
{
	const int32 Slot = GetOwnSlot();
	if (Slot < 0)
	{
		return nullptr;
	}
	for (const TPair<TWeakObjectPtr<ANCLPlayerAvatar>, TWeakObjectPtr<USkeletalMeshComponent>>& Pair : Runners)
	{
		if (const ANCLPlayerAvatar* Avatar = Pair.Key.Get(); Avatar && Avatar->GetPlayerSlot() == Slot)
		{
			return Avatar;
		}
	}
	return nullptr;
}

void ANCLShowcaseView::AddStandIns()
{
	APlayerController* Controller = GetWorld()->GetFirstPlayerController();
	UNCLWorkloadSubsystem* Workload = GetWorld()->GetSubsystem<UNCLWorkloadSubsystem>();
	if (!Controller || !Workload || GetOwnSlot() < 0)
	{
		return;         // the local player has not joined yet
	}
	// The workload's own join path (the one the game mode uses), with the local controller as the owner: each call takes
	// the next free slot and its seeded loop. Only the avatar and the attack spread need the players; no one is connected.
	for (int32 Index = 0; Index < StandIns; ++Index)
	{
		Workload->AddPlayer(Controller);
	}
	bStandInsAdded = true;
	UE_LOG(LogNetCostLab, Display, TEXT("NCL showcase: %d stand-in players added (standalone)"), StandIns);
}

void ANCLShowcaseView::DressDrones(double Now)
{
	const int32 OwnSlot = GetOwnSlot();
	const ANCLPlayerAvatar* OwnAvatar = FindOwnAvatar();
	const float BeamReach = bStandalone ? BeamMaxDistanceStandalone : BeamMaxDistanceClient;
	HeldDrones = 0;
	ThreatDrones = 0;
	// Standalone (the server's own view, as in a Movie Render Queue render): a drone attacking ANY player is a threat (to
	// that player) and its beam goes to that player. On a client only the drones attacking this client's player are.
	TArray<const ANCLPlayerAvatar*, TInlineAllocator<8>> AvatarBySlot;
	if (bStandalone)
	{
		for (const TPair<TWeakObjectPtr<ANCLPlayerAvatar>, TWeakObjectPtr<USkeletalMeshComponent>>& Pair : Runners)
		{
			if (const ANCLPlayerAvatar* Avatar = Pair.Key.Get(); Avatar && Avatar->GetPlayerSlot() >= 0)
			{
				if (AvatarBySlot.Num() <= Avatar->GetPlayerSlot())
				{
					AvatarBySlot.SetNumZeroed(Avatar->GetPlayerSlot() + 1);
				}
				AvatarBySlot[Avatar->GetPlayerSlot()] = Avatar;
			}
		}
	}

	for (TActorIterator<ANCLDrone> It(GetWorld()); It; ++It)
	{
		ANCLDrone* Drone = *It;
		++HeldDrones;
		FDroneLook& Look = DroneLooks.FindOrAdd(Drone);
		if (!Look.Ring.IsValid() && DroneBodyMesh && DroneRingMesh)
		{
			// New to this machine (spawned, or relevant again on a client): its own body and ring, attached to its root,
			// so the replicated movement carries them. Created with the drone as outer: they die with it.
			UStaticMeshComponent* Body = NewObject<UStaticMeshComponent>(Drone);
			Body->SetStaticMesh(DroneBodyMesh);
			Body->SetMaterial(0, DroneBodyMaterial);
			Body->SetRelativeScale3D(DroneBodyScale);
			Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			// 256 moving parts would make the renderer rebuild its global distance field every frame; they are too small to matter there.
			Body->bAffectDistanceFieldLighting = false;
			Body->SetupAttachment(Drone->GetRootComponent());
			Body->RegisterComponent();

			UStaticMeshComponent* Ring = NewObject<UStaticMeshComponent>(Drone);
			Ring->SetStaticMesh(DroneRingMesh);
			Ring->SetMaterial(0, DroneRingMaterial);
			Ring->SetRelativeScale3D(DroneRingScale);
			Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Ring->bAffectDistanceFieldLighting = false;
			Ring->SetCastShadow(false);
			Ring->SetupAttachment(Drone->GetRootComponent());
			Ring->RegisterComponent();
			Look.Ring = Ring;
			Look.Class = -1;
		}

		const int32 TargetSlot = Drone->GetState().TargetSlot;
		const bool bThreat = bStandalone ? TargetSlot >= 0 : (OwnSlot >= 0 && TargetSlot == OwnSlot);
		const ANCLPlayerAvatar* Target = bStandalone ? (AvatarBySlot.IsValidIndex(TargetSlot) ? AvatarBySlot[TargetSlot] : nullptr) : OwnAvatar;
		ThreatDrones += bThreat ? 1 : 0;
		if (UStaticMeshComponent* Ring = Look.Ring.Get(); Ring && Look.Class != static_cast<int8>(bThreat))
		{
			const FLinearColor Colour = bThreat ? ThreatColor : AmbientColor;
			Ring->SetCustomPrimitiveDataVector3(0, FVector(Colour.R, Colour.G, Colour.B));
			Look.Class = static_cast<int8>(bThreat);
		}

		// The beam: from a threat drone to the avatar it attacks (chest height), within reach; hidden otherwise.
		const bool bBeam = bThreat && Target && BeamMesh
			&& FVector::Dist(Drone->GetActorLocation(), Target->GetActorLocation()) <= BeamReach;
		UStaticMeshComponent* Beam = Look.Beam.Get();
		if (bBeam && !Beam)
		{
			Beam = NewObject<UStaticMeshComponent>(Drone);
			Beam->SetStaticMesh(BeamMesh);
			Beam->SetMaterial(0, BeamMaterial);
			Beam->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Beam->bAffectDistanceFieldLighting = false;
			Beam->SetCastShadow(false);
			Beam->SetupAttachment(Drone->GetRootComponent());
			Beam->RegisterComponent();
			Look.Beam = Beam;
		}
		if (Beam)
		{
			Beam->SetVisibility(bBeam);
			if (bBeam)
			{
				// The beam mesh is a 100 cm cylinder along Z, centred on its origin.
				const FVector From = Drone->GetActorLocation();
				const FVector To = Target->GetActorLocation() - FVector(0.0, 0.0, 55.0);
				const FVector Span = To - From;
				Beam->SetWorldTransform(FTransform(FRotationMatrix::MakeFromZ(Span).Rotator(), From + 0.5 * Span,
					FVector(BeamWidth / 100.0, BeamWidth / 100.0, Span.Size() / 100.0)));
			}
		}
	}

	// Forget drones this machine no longer holds (a client destroys a drone that stopped being relevant).
	for (auto It = DroneLooks.CreateIterator(); It; ++It)
	{
		if (!It.Key().IsValid())
		{
			It.RemoveCurrent();
		}
	}
}

void ANCLShowcaseView::DressAvatars()
{
	for (TActorIterator<ANCLPlayerAvatar> It(GetWorld()); It; ++It)
	{
		ANCLPlayerAvatar* Avatar = *It;
		TWeakObjectPtr<USkeletalMeshComponent>& Runner = Runners.FindOrAdd(Avatar);
		if (Runner.IsValid() || !RunnerMesh)
		{
			continue;
		}
		USkeletalMeshComponent* Mesh = NewObject<USkeletalMeshComponent>(Avatar);
		Mesh->SetSkeletalMeshAsset(RunnerMesh);
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetupAttachment(Avatar->GetRootComponent());
		// The avatar faces its direction of travel along +X; the mannequin's front is +Y.
		Mesh->SetRelativeLocationAndRotation(FVector(0.0, 0.0, RunnerOffsetZ), FRotator(0.0, -90.0, 0.0));
		Mesh->RegisterComponent();
		if (RunAnim)
		{
			Mesh->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Mesh->PlayAnimation(RunAnim, true);
			// The jog clip carries root motion (the root bone travels about 6 m/s). Single-node playback only locks the root
			// when root motion is extracted, so extract it and throw it away: the avatar's replicated position moves the mesh.
			if (UAnimInstance* Anim = Mesh->GetAnimInstance())
			{
				Anim->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);
			}
			Mesh->SetPlayRate(NCLShowcase::AvatarSpeed / FMath::Max(RunAnimSpeed, 1.0f));
		}
		Runner = Mesh;
	}
	for (auto It = Runners.CreateIterator(); It; ++It)
	{
		if (!It.Key().IsValid())
		{
			It.RemoveCurrent();
		}
	}
}

void ANCLShowcaseView::UpdateProps(double Now)
{
	if (LampLevels.IsEmpty())
	{
		return;
	}
	TBitArray<> Held(false, LampLevels.Num());
	for (TActorIterator<ANCLProp> It(GetWorld()); It; ++It)
	{
		const int32 Index = It->GetPropIndex();
		if (!LampLevels.IsValidIndex(Index))
		{
			continue;           // its index has not arrived yet
		}
		Held[Index] = true;
		const uint32 Crc = It->GetStateCrc();
		// A change of the replicated fields of a prop this machine already held: one of its changes arrived.
		if (PropCrcs[Index] != 0 && PropCrcs[Index] != Crc)
		{
			PropFlashTimes[Index] = Now;
		}
		PropCrcs[Index] = Crc;
	}
	HeldProps = 0;
	bool bDirty = false;
	for (int32 Index = 0; Index < LampLevels.Num(); ++Index)
	{
		float Level = 0.f;
		if (Held[Index])
		{
			++HeldProps;
			const double Age = Now - PropFlashTimes[Index];
			const float Flash = Age < FlashSeconds ? static_cast<float>(1.0 - Age / FlashSeconds) : 0.f;
			Level = FMath::Max(HeldLevel, Flash);
		}
		else
		{
			PropCrcs[Index] = 0;    // not held: the next arrival is a first state, not a change
		}
		if (!FMath::IsNearlyEqual(Level, LampLevels[Index], 0.01f))
		{
			LampLevels[Index] = Level;
			Lamps->SetCustomDataValue(Index, 0, Level);
			bDirty = true;
		}
	}
	if (bDirty)
	{
		Lamps->MarkRenderStateDirty();
	}
}

bool ANCLShowcaseView::PrepareTruth()
{
	const ANCLGameState* GameState = GetWorld()->GetGameState<ANCLGameState>();
	if (!GameState || !GameState->GetRunInfo().IsSet())
	{
		return false;
	}
	const FNCLRunInfo& Info = GameState->GetRunInfo();
	UNCLWorkloadSubsystem::FSettings Settings;
	Settings.Seed = Info.Seed;
	Settings.NumDrones = Info.NumDrones;
	Settings.NumProps = Info.NumProps;
	UNCLWorkloadSubsystem::FPlan Plan = UNCLWorkloadSubsystem::MakePlan(Settings);
	if (Plan.Hash != Info.WorkloadHash)
	{
		UE_LOG(LogNetCostLab, Warning, TEXT("NCL showcase: plan hash 0x%08X differs from the server's 0x%08X; no truth shown"),
			Plan.Hash, Info.WorkloadHash);
		bTruthFailed = true;
		return false;
	}
	TruthLoops = MoveTemp(Plan.DroneLoops);
	Seed = Info.Seed;
	AnchorClock = Info.ClockAtAnchor;
	AnchorWorldSeconds = Info.WorldSecondsAtAnchor;
	bTruthReady = true;
	UE_LOG(LogNetCostLab, Display, TEXT("NCL showcase: truth ready (hash 0x%08X)"), Plan.Hash);
	return true;
}

double ANCLShowcaseView::ServerTimeNow() const
{
	return AnchorWorldSeconds + (FPlatformTime::Seconds() - AnchorClock);
}

void ANCLShowcaseView::UpdateCamera(double Now)
{
	APlayerController* Controller = GetWorld()->GetFirstPlayerController();
	const ANCLPlayerAvatar* Followed = nullptr;
	const int32 Slot = CamSlot >= 0 ? CamSlot : GetOwnSlot();
	for (const TPair<TWeakObjectPtr<ANCLPlayerAvatar>, TWeakObjectPtr<USkeletalMeshComponent>>& Pair : Runners)
	{
		if (const ANCLPlayerAvatar* Avatar = Pair.Key.Get(); Avatar && Avatar->GetPlayerSlot() == Slot)
		{
			Followed = Avatar;
		}
	}
	if (!Controller || !Followed)
	{
		return;
	}
	// Orbit the player's TRUE position when it is known (the seeded loop at the server's time: smooth), else the avatar
	// as shown. Replicated positions step at the server's 30 Hz, which would shake a camera that follows them.
	FVector Focus = Followed->GetActorLocation();
	double Facing = Followed->GetActorRotation().Yaw;
	if (bTruthReady)
	{
		const UNCLWorkloadSubsystem::FLoop Loop = UNCLWorkloadSubsystem::MakeAvatarLoop(Seed, Slot);
		Focus = UNCLWorkloadSubsystem::LoopPosition(Loop, ServerTimeNow());
		Facing = UNCLWorkloadSubsystem::LoopFacing(Loop, ServerTimeNow()).Yaw;
	}
	Focus.Z += CamFocusHeight;
	const double Angle = FMath::DegreesToRadians(CamStart + CamSpeed * Now + (bCamRelative ? Facing : 0.0));
	const FVector Eye = Focus + FVector(CamRadius * FMath::Cos(Angle), CamRadius * FMath::Sin(Angle), CamHeight);
	Camera->SetFieldOfView(CamFOV);
	// The whole actor moves, not just its camera: with authority (a standalone game) ANCLPlayerController answers the
	// view point from the view target ACTOR's transform (NCLPlayerController.cpp), and ULocalPlayer::GetViewPoint renders
	// from that (LocalPlayer.cpp:716). The crates and lamps use absolute transforms, so they stay where they are.
	SetActorLocationAndRotation(Eye, (Focus - Eye).Rotation());
	if (bTakeView && Controller->GetViewTarget() != this)
	{
		Controller->SetViewTarget(this);     // local only: the server keeps the avatar as this player's view target
	}
}

void ANCLShowcaseView::UpdateTruthAndHud(double Now)
{
	const int32 OwnSlot = GetOwnSlot();
	if (bTruthReady)
	{
		const double ServerTime = ServerTimeNow();
		for (TActorIterator<ANCLDrone> It(GetWorld()); It; ++It)
		{
			const int32 Index = It->GetDroneIndex();
			if (!TruthLoops.IsValidIndex(Index))
			{
				continue;
			}
			const FVector Shown = It->GetActorLocation();
			const FVector Truth = UNCLWorkloadSubsystem::LoopPosition(TruthLoops[Index], ServerTime);
			const bool bThreat = OwnSlot >= 0 && It->GetState().TargetSlot == OwnSlot;
			ErrorSamples.Add({Now, static_cast<float>(FVector::Dist(Shown, Truth)), bThreat});
			// The error line: from where this client shows the drone to where the server has it now.
			const FColor Colour = bThreat ? FColor(255, 120, 60) : FColor(160, 230, 255);
			DrawDebugLine(GetWorld(), Shown, Truth, Colour, false, -1.f, SDPG_World, 2.5f);
			DrawDebugPoint(GetWorld(), Truth, 7.f, Colour, false, -1.f, SDPG_World);
		}
	}
	ErrorSamples.RemoveAll([Now](const FErrorSample& Sample) { return Now - Sample.Time > NCLShowcase::ErrorWindowSeconds; });

	if (Now >= NextHudTime)
	{
		NextHudTime = Now + NCLShowcase::HudIntervalSeconds;
		TArray<float> Threat;
		TArray<float> Ambient;
		for (const FErrorSample& Sample : ErrorSamples)
		{
			(Sample.bThreat ? Threat : Ambient).Add(Sample.ErrorCm);
		}
		ThreatMedianCm = NCLShowcase::Median(Threat);
		AmbientMedianCm = NCLShowcase::Median(Ambient);
	}
	if (!GEngine)
	{
		return;
	}
	const FVector2D Scale(1.35, 1.35);
	const int32 Key = NCLShowcase::HudKeyBase;
	GEngine->AddOnScreenDebugMessage(Key + 3, 0.f, FColor(200, 200, 200),
		TEXT("Live values from this one run on one PC: illustrative only. The results are the bench batch (N = 8)."), false, Scale);
	GEngine->AddOnScreenDebugMessage(Key + 2, 0.f, FColor(255, 255, 255),
		bTruthReady
			? FString::Printf(TEXT("Position error (shown vs true), median of the last 2 s:  attacking me %s   |   others %s"),
				*NCLShowcase::Cm(ThreatMedianCm), *NCLShowcase::Cm(AmbientMedianCm))
			: FString(TEXT("Position error: waiting for the server's clock anchor")), false, Scale);
	GEngine->AddOnScreenDebugMessage(Key + 1, 0.f, FColor(255, 255, 255),
		FString::Printf(TEXT("Held by this client (150 m relevancy): %d of 256 drones, %d of 768 props   |   attacking me: %d"),
			HeldDrones, HeldProps, ThreatDrones), false, Scale);
	GEngine->AddOnScreenDebugMessage(Key, 0.f, FColor(255, 196, 120),
		FString::Printf(TEXT("NetCostLab Showcase  |  live client view, dedicated server + 8 clients  |  %s"),
			*NCLShowcase::ConfigText(ConfigLabel)), false, Scale);
}
