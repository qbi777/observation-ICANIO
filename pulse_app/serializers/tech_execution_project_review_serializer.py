from rest_framework import serializers
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.organisation import Organisation
from datetime import datetime


def get_org_id_from_db():
    org = Organisation.objects.filter(is_deleted=False).first()
    if not org:
        raise ValueError("No active organisation found in the database.")
    return org.id


class TechExecutionProjectReviewSerializer(serializers.ModelSerializer):
    master_metric_name = serializers.CharField(read_only=True)

    class Meta:
        model = TechExecutionProjectReview
        fields = ["master_metric", "score", "comments", "month", "year", "master_metric_name"]
        validators = []

    def validate(self, attrs):
        master_metric = attrs.get("master_metric") or getattr(self.instance, "master_metric", None)
        score = attrs.get("score", getattr(self.instance, "score", None))

        if master_metric is None:
            raise serializers.ValidationError("Master metric is required.")

        if score is not None and score > master_metric.scoring_criteria:
            raise serializers.ValidationError(
                f"Score cannot exceed scoring criteria of {master_metric.scoring_criteria}."
            )

        return attrs

    def update(self, instance, validated_data):
        request = self.context.get("request")
        score = validated_data.get("score", instance.score)
        comments = validated_data.get("comments", instance.comments)

        scoring_criteria = instance.master_metric.scoring_criteria or 5
        score_percentage = round((float(score) / float(scoring_criteria)) * 100, 2)

        instance.score = score
        instance.score_percentage = score_percentage
        instance.comments = comments
        instance.reviewer = request.user
        instance.updated_by = request.user

        # Update month and year if provided
        if "month" in validated_data:
            instance.month = validated_data["month"]
        if "year" in validated_data:
            instance.year = validated_data["year"]

        instance.save(update_fields=[
            "score", "score_percentage", "comments",
            "reviewer", "updated_by", "updated_at", "month", "year"
        ])
        return instance

    def create(self, validated_data):
        """
        Create method for direct serializer usage (if needed).
        """
        request = self.context.get("request")
        master_metric = validated_data.get("master_metric")
        month = validated_data.get("month", datetime.now().strftime("%B"))
        year = validated_data.get("year", datetime.now().year)

        # Calculate score_percentage
        score = validated_data.get("score", 0)
        scoring_criteria = master_metric.scoring_criteria or 5
        score_percentage = round((float(score) / float(scoring_criteria)) * 100, 2)

        return TechExecutionProjectReview.objects.create(
            master_metric=master_metric,
            master_metric_name=master_metric.sub_category,
            score=score,
            score_percentage=score_percentage,
            comments=validated_data.get("comments"),
            month=month,
            year=year,
            reviewer=request.user,
            created_by=request.user,
            updated_by=request.user,
            **{k: v for k, v in validated_data.items() if k not in ["master_metric", "score", "comments", "month", "year"]}
        )