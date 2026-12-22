output "alb_dns_name" {
  description = "Public DNS name of the load balancer."
  value       = aws_lb.this.dns_name
}

output "alb_arn" {
  description = "ARN of the load balancer."
  value       = aws_lb.this.arn
}

output "app_security_group_id" {
  description = "Security group of the app instances; grant this access to downstream services (e.g. the database)."
  value       = aws_security_group.app.id
}

output "autoscaling_group_name" {
  description = "Name of the Auto Scaling group."
  value       = aws_autoscaling_group.app.name
}

output "target_group_arn" {
  description = "ARN of the target group behind the listener."
  value       = aws_lb_target_group.app.arn
}
