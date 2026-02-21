from rest_framework import serializers
from pulse_app.model.tech_execution_project_review import TechExecutionProjectReview
from pulse_app.model.tech_execution_master_metric import TechExecutionMasterMetric

class TechExecutionProjectReviewSerializer(serializers.ModelSerializer):

    class Meta:
        model = TechExecutionProjectReview
        fields = [
            "master_metric",
            "score",
            "comments"
        ]
        validators = []

    def validate(self, attrs):
        master_metric = attrs.get("master_metric") or getattr(self.instance, "master_metric", None)
        score = attrs.get("score", getattr(self.instance, "score", None))

        if master_metric is None:
            raise serializers.ValidationError("Master metric is required.")

        if score is not None and score > master_metric.scoring_criteria:
            raise serializers.ValidationError(
                f"Score cannot exceed {master_metric.scoring_criteria}"
            )

        return attrs


    def create(self, validated_data):
        request = self.context.get("request")
        project = self.context.get("project")

        master_metric = validated_data.get("master_metric")
        score = validated_data.get("score")
        comments = validated_data.get("comments")

        score_percentage = (score / master_metric.scoring_criteria) * 100

        review, created = TechExecutionProjectReview.objects.update_or_create(
            project=project,
            master_metric=master_metric,
            defaults={
                "score": score,
                "score_percentage": score_percentage,
                "comments": comments,
                "reviewer": request.user
            }
        )

        return review