// P05 NetCostLab (showcase) - makes the replicated workload visible in the Showcase map: what each drone is doing for
// this player, which props this client holds, and how far each drone's shown position is from the truth. Media only: no
// benchmark or test uses it, and it changes nothing the workload, the replication systems or the director do.

#pragma once

#include "GameFramework/Actor.h"
#include "NCLWorkloadSubsystem.h"
#include "NCLShowcaseView.generated.h"

class ANCLDrone;
class ANCLPlayerAvatar;
class UAnimSequence;
class UCameraComponent;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class USkeletalMesh;
class USkeletalMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;

/**
 * The bench actors (ANCLDrone, ANCLProp, ANCLPlayerAvatar) have no visible parts. On every machine that renders (a client,
 * or a standalone game such as a Movie Render Queue render; never a dedicated server) this actor dresses them, locally:
 *  - every drone it holds gets a body and a glowing ring, attached to the drone, so replicated movement moves them. The
 *    ring is red-orange while the drone attacks THIS player (the "threat" class of the bench and of the C5 prioritiser)
 *    and cyan otherwise; a threat drone within BeamMaxDistance also draws a beam to this player's avatar. In a
 *    standalone game (the server's own view: a Movie Render Queue render) every drone attacking any player is drawn as a
 *    threat, with its beam to the player it attacks;
 *  - every avatar gets a running mannequin;
 *  - the 768 props are crates at the seeded plan's positions (static dressing, always visible); each has a lamp that is
 *    lit while this client holds the replicated prop (it is relevant, within 150 m) and flashes when one of the prop's
 *    replicated changes arrives.
 * On a network client, once the director has published the run's clock anchor (ANCLGameState::GetRunInfo), it also
 * computes every held drone's TRUE position (the same rebuild of the seeded plan the bench's client uses) and, with
 * -NCLShowcaseHud, draws a line from the shown position to the truth and prints the live position error per class.
 * Those numbers are this run's own and illustrative; every result of the project comes from the bench batches.
 *
 * Camera: the actor's camera orbits a player's avatar (this player's, or CamSlot's). On a client, or with
 * -NCLShowcaseFollowCam, it becomes the local view target; a Level Sequence can also cut to this actor and key the
 * Interp camera properties (a Movie Render Queue tracking shot). The server never sees it: ANCLPlayerController::GetPlayerViewPoint answers from the server's own view
 * target, so relevancy and priority are exactly as in the bench.
 *
 * Command line (all optional):
 *   -NCLShowcaseHud            the status lines and the error lines (real-time capture; Movie Render Queue does not draw them)
 *   -NCLShowcaseFollowCam      make the camera the view target in a standalone game too
 *   -NCLCamRadius=CM (900) -NCLCamHeight=CM (420) -NCLCamSpeed=DEG/S (6) -NCLCamStart=DEG (200) -NCLCamFOV=DEG (62)
 *   -NCLConfig=C1..C6          the label shown in the status line (the server's configuration; the bench's own switch)
 *   -NCLShowcaseStandIns=N     standalone only: N more players join the workload (slots 1..N, the bench's own seeded
 *                              loops), so a Movie Render Queue render shows the bench's 8 players and the drones spread
 *                              their attacks over 8 players as in the bench; they have no connection and nothing is sent
 */
UCLASS()
class ANCLShowcaseView : public AActor
{
	GENERATED_BODY()

public:
	ANCLShowcaseView();

	//~ Begin AActor
	virtual void Tick(float DeltaSeconds) override;
	//~ End AActor

	/** The seeded plan as JSON: drone loops, the avatar loops of slots 0..NumAvatars-1 and the prop positions (cm, radians,
	 *  rad/s). The scene script calls it (unreal.NCLShowcaseView.make_plan_json) to keep the dressing off the paths. */
	UFUNCTION(BlueprintCallable, Category = "Showcase")
	static FString MakePlanJson(int32 Seed, int32 NumDrones, int32 NumProps, int32 NumAvatars);

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	//~ End AActor

private:
	/** The local dressing of one drone. Weak: the components belong to the drone, which a client destroys when the drone
	 *  stops being relevant. */
	struct FDroneLook
	{
		TWeakObjectPtr<UStaticMeshComponent> Ring;
		TWeakObjectPtr<UStaticMeshComponent> Beam;
		int8 Class = -1;            // 0 ambient, 1 threat; -1 not set yet
	};

	/** One position-error sample (client): when, how large, and which class. */
	struct FErrorSample
	{
		double Time = 0.0;
		float ErrorCm = 0.f;
		bool bThreat = false;
	};

	void DressDrones(double Now);
	void DressAvatars();
	void UpdateProps(double Now);
	void UpdateCamera(double Now);
	void UpdateTruthAndHud(double Now);

	/** The avatar of this machine's player (slot from ANCLPlayerController), or null. */
	const ANCLPlayerAvatar* FindOwnAvatar() const;
	int32 GetOwnSlot() const;
	/** Standalone only: once the local player has its slot, add StandIns more players to the workload (once). */
	void AddStandIns();
	/** True once the run's clock anchor has arrived and the plan rebuilt from it has the server's hash. */
	bool PrepareTruth();
	/** The server's world time now, from the shared clock (valid after PrepareTruth). */
	double ServerTimeNow() const;

	// --- Set by the scene script -----------------------------------------------------------------------------------------

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UStaticMesh> DroneBodyMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UMaterialInterface> DroneBodyMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UStaticMesh> DroneRingMesh;

	/** Emissive; its colour is the component's custom primitive data 0..2 (set per drone). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UMaterialInterface> DroneRingMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	FVector DroneBodyScale = FVector(0.55, 0.55, 0.30);

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	FVector DroneRingScale = FVector(0.64, 0.64, 0.05);

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	FLinearColor AmbientColor = FLinearColor(0.10f, 0.75f, 1.0f);

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	FLinearColor ThreatColor = FLinearColor(1.0f, 0.22f, 0.04f);

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UStaticMesh> BeamMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	TObjectPtr<UMaterialInterface> BeamMaterial;

	/** Beam width in cm (the beam mesh is 100 cm across). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	float BeamWidth = 3.0f;

	/** A threat drone farther than this from the player's avatar draws no beam. On a client, every held drone is within
	 *  150 m; in a standalone game every attack targets the one player, so a shorter reach keeps the picture readable. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	float BeamMaxDistanceClient = 15000.0f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Drones")
	float BeamMaxDistanceStandalone = 3500.0f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Players")
	TObjectPtr<USkeletalMesh> RunnerMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Players")
	TObjectPtr<UAnimSequence> RunAnim;

	/** The ground speed the run animation shows at play rate 1, in cm/s; the play rate scales it to the avatar's 300 cm/s. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Players")
	float RunAnimSpeed = 600.0f;

	/** The avatar actor sits at eye height (180 cm); the mannequin's root is at its feet. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Players")
	float RunnerOffsetZ = -180.0f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	TObjectPtr<UStaticMesh> CrateMesh;

	/** The crate scan is a long ammunition box (182 x 98 x 30 cm); scaled down it reads as a pickup. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	float CrateScale = 0.6f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	TObjectPtr<UStaticMesh> LampMesh;

	/** Emissive; its strength is the instance's custom data 0. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	TObjectPtr<UMaterialInterface> LampMaterial;

	/** Height of the lamp above the crate's top, and its scale. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	float LampHeight = 3.5f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	float LampScale = 0.07f;

	/** Lamp level while the prop is held, and how long a change's flash takes to fade back to it (seconds). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	float HeldLevel = 0.18f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Props")
	float FlashSeconds = 1.2f;

	// --- Follow camera (Interp: a Level Sequence can key them; the command-line switches set their start values) ---------

	/** Orbit radius and height above the focus (cm), orbit speed (degrees per second of world time) and start angle. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamRadius = 900.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamHeight = 420.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamSpeed = 6.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamStart = 200.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamFOV = 62.f;

	/** The focus point's height relative to the avatar (whose origin is at eye height, 180 cm): -60 = chest. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	float CamFocusHeight = -60.f;

	/** Measure the orbit angle from the avatar's facing instead of from world +X (a tracking shot that stays beside it). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	bool bCamRelative = false;

	/** The player slot to follow; -1 = the local player's own. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase|Camera")
	int32 CamSlot = -1;

	// --- Components and run state ----------------------------------------------------------------------------------------

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Crates;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Lamps;

	TMap<TWeakObjectPtr<ANCLDrone>, FDroneLook> DroneLooks;
	TMap<TWeakObjectPtr<ANCLPlayerAvatar>, TWeakObjectPtr<USkeletalMeshComponent>> Runners;

	/** Per prop index: the last replicated CRC seen (0 = not held), the time of its last flash, the lamp level shown. */
	TArray<uint32> PropCrcs;
	TArray<double> PropFlashTimes;
	TArray<float> LampLevels;

	bool bActive = false;
	bool bStandalone = false;
	bool bHud = false;
	bool bTakeView = false;
	int32 StandIns = 0;
	bool bStandInsAdded = false;
	FString ConfigLabel;

	// Client truth (the bench client's method: the seeded plan rebuilt from the replicated run info, ANCLGameState.h).
	TArray<UNCLWorkloadSubsystem::FLoop> TruthLoops;     // per drone index
	bool bTruthReady = false;
	bool bTruthFailed = false;
	double AnchorClock = 0.0;
	double AnchorWorldSeconds = 0.0;
	int32 Seed = 1;
	TArray<FErrorSample> ErrorSamples;
	double NextHudTime = 0.0;
	float ThreatMedianCm = -1.f;
	float AmbientMedianCm = -1.f;
	int32 HeldDrones = 0;
	int32 ThreatDrones = 0;
	int32 HeldProps = 0;
};
